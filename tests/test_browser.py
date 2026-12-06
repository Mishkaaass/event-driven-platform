"""Exercise the actual frontend using deterministic test doubles, not Kafka."""
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from conftest import FakeBroker, FakeStore
from fastapi.testclient import TestClient
from playwright.sync_api import expect, sync_playwright

from eventlab.api import create_app
from eventlab.domain import GROUPS, DeploymentEvent

pytestmark = pytest.mark.skipif(os.environ.get("RUN_BROWSER") != "1", reason="set RUN_BROWSER=1 for Chromium tests")
TOKEN = "b" * 64


@pytest.fixture
def server():
    store = FakeStore()
    broker = FakeBroker(store)
    with TestClient(create_app(store, broker, TOKEN), base_url="http://localhost") as client:
        yield client, store, broker



def open_fixture(page, client):
    # Hosted CI uses actual HTTP routing and the response CSP. The optional
    # offline path uses in-memory content and a test-only request bridge when
    # browser navigation is prohibited in a build environment. It does not
    # establish CSP or network behavior, and is never used by the app.
    if os.environ.get("OFFLINE_BROWSER_FIXTURE") == "1":
        root = Path(__file__).parents[1] / "eventlab" / "static"
        def request(path, method, headers, body):
            if not path.startswith("/api/"):
                raise ValueError("fixture request outside API")
            response = client.request(method, path, headers=headers, content=body)
            return {"status": response.status_code, "body": response.json()}
        page.expose_function("fixtureRequest", request)
        page.set_content((root / "index.html").read_text().replace(
            '<link rel="stylesheet" href="/assets/studio.css">', '').replace(
            '<script src="/assets/studio.js" defer></script>', ''))
        page.add_style_tag(content=(root / "studio.css").read_text())
        page.evaluate("""() => {
          window.fetch = async (path, options) => {
            const data = await fixtureRequest(path, options.method, options.headers, options.body || null);
            return {status:data.status, ok:data.status >= 200 && data.status < 300, json:async()=>data.body};
          };
          if (!crypto.randomUUID) Object.defineProperty(crypto, 'randomUUID', {value:()=>{
            const bytes=crypto.getRandomValues(new Uint8Array(16)); bytes[6]=(bytes[6]&15)|64; bytes[8]=(bytes[8]&63)|128;
            const hex=Array.from(bytes, x=>x.toString(16).padStart(2,'0')).join('');
            return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
          }});
        }""")
        page.add_script_tag(content=(root / "studio.js").read_text())
        return

    def route_request(route):
        req = route.request
        parsed = urlsplit(req.url)
        if parsed.hostname != "127.0.0.1" or parsed.port != 18004:
            route.abort()
            return
        headers = {k: v for k, v in req.headers.items() if k.lower() != "host"}
        response = client.request(req.method, parsed.path + ("?" + parsed.query if parsed.query else ""),
                                  headers=headers, content=req.post_data_buffer)
        route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.content)
    page.route("**/*", route_request)
    page.goto("http://127.0.0.1:18004/")


def test_studio_real_ui(server):
    client, store, broker = server
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN") or None,
                                    headless=True, args=["--no-sandbox"] if os.environ.get("BROWSER_BIN") else [])
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        open_fixture(page, client)
        expect(page.locator("#login")).to_be_visible()
        page.locator("#token").fill(TOKEN)
        page.get_by_role("button", name="Connect", exact=True).click()
        expect(page.locator("#workspace")).to_be_visible()
        expect(page.locator("#kpi-audit")).to_have_text("0")
        page.locator('[data-view="producer"]').click()
        page.locator("#publish").click()
        expect(page.locator("#notice")).to_contain_text("Lifecycle acknowledged")
        assert len(broker.messages) == 2
        page.locator('[data-view="audit"]').click()
        expect(page.locator("#audit-table tr")).to_have_count(2)
        page.get_by_role("button", name="Inspect", exact=True).first.click()
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.locator("#selected")).to_be_visible()
        expect(page.locator("#selected")).to_contain_text("event_id")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).not_to_be_visible()
        expect(page.locator("#selected")).to_have_text("")
        page.get_by_role("button", name="Replay", exact=True).first.click()
        expect(page.locator("#notice")).to_contain_text("Replayed original event")
        assert len(broker.messages) == 3 and len(store.events) == 2
        page.locator('[data-view="reliability"]').click()
        page.locator("#controls .group").filter(has_text="Analytics").get_by_role("button", name="Pause").click()
        expect(page.locator("#controls .group").filter(has_text="Analytics").get_by_role("button", name="Resume")).to_be_visible()
        assert store.paused["analytics"]
        page.locator("#controls .group").filter(has_text="Analytics").get_by_role("button", name="Resume").click()
        expect(page.locator("#controls .group").filter(has_text="Analytics").get_by_role("button", name="Pause")).to_be_visible()
        page.locator("#poison").click()
        expect(page.locator("#notice")).to_contain_text("Poison record accepted")
        page.locator('[data-view="analytics"]').click()
        expect(page.locator("#distinct")).to_have_text("1")
        page.locator('[data-view="overview"]').click()
        if os.environ.get("SCREENSHOT_PATH"):
            page.locator("#notice").evaluate("e=>e.hidden=true")
            page.screenshot(path=os.environ["SCREENSHOT_PATH"], full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.get_by_role("button", name="Disconnect", exact=True).click()
        expect(page.locator("#login")).to_be_visible()
        if os.environ.get("OFFLINE_BROWSER_FIXTURE") != "1":
            assert page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
        assert page.locator("#audit-table tr").count() == 0
        assert page.locator("#kpi-audit").inner_text() == "—"
        assert not errors
        browser.close()


def test_explorer_inspector_pagination_and_refresh(server):
    client, store, broker = server
    # Long table: the old below-the-fold JSON did not provide a visible result.
    for i in range(37):
        event = DeploymentEvent(service="event-platform", event_type="deployment.started" if i % 2 == 0
                                else "deployment.succeeded", revision=f"{i:07x}",
                                duration_ms=None if i % 2 == 0 else 1200)
        broker.publish(event)
    first = next(iter(store.events.values())).payload()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN") or None,
                                    headless=True, args=["--no-sandbox"] if os.environ.get("BROWSER_BIN") else [])
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        open_fixture(page, client)
        assert page.locator(".brand .logo, .brand svg").count() == 0
        page.locator("#token").fill(TOKEN)
        page.get_by_role("button", name="Connect", exact=True).click()
        expect(page.locator("#workspace")).to_be_visible()
        page.locator('[data-view="audit"]').click()
        expect(page.locator("#audit-table tr")).to_have_count(12)
        expect(page.locator("#audit-page")).to_have_text("Page 1 of 4")
        expect(page.locator("#audit-prev")).to_be_disabled()
        button = page.get_by_role("button", name="Inspect", exact=True).first
        button.evaluate("e=>window.originalInspectButton=e")
        page.locator("#refresh").click()
        expect(page.locator("#refresh")).to_be_enabled()
        assert button.evaluate("e=>e===window.originalInspectButton")
        button.click()
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.locator("#close-inspector")).to_be_focused()
        expect(page.locator("#inspect-id")).to_have_text(first["event_id"])
        expect(page.locator("#inspect-key")).to_have_text(first["deployment_id"])
        expect(page.locator("#inspect-position")).to_have_text("0 / 0")
        assert page.locator("#selected").evaluate("e=>JSON.parse(e.textContent)") == first
        # A refresh while the dialog is open must not dismiss or replace it.
        page.wait_for_timeout(3900)
        expect(page.get_by_role("dialog")).to_be_visible()
        assert page.locator("#selected").evaluate("e=>JSON.parse(e.textContent)") == first
        if os.environ.get("INSPECTOR_SCREENSHOT_PATH"):
            page.screenshot(path=os.environ["INSPECTOR_SCREENSHOT_PATH"])
        page.locator("#copy-envelope").click()
        expect(page.locator("#copy-status")).to_contain_text("JSON")
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).not_to_be_visible()
        expect(button).to_be_focused()
        page.locator("#audit-next").click()
        expect(page.locator("#audit-page")).to_have_text("Page 2 of 4")
        page.locator("#audit-next").click()
        page.locator("#audit-next").click()
        expect(page.locator("#audit-table tr")).to_have_count(1)
        expect(page.locator("#audit-next")).to_be_disabled()
        page.locator("#audit-type").select_option("deployment.succeeded")
        expect(page.locator("#audit-page")).to_have_text("Page 1 of 2")
        expect(page.locator("#audit-count")).to_contain_text("18 matching")
        page.locator("#audit-filter").fill(first["event_id"])
        expect(page.locator("#audit-table")).to_contain_text("No matching events")
        page.locator("#audit-type").select_option("")
        expect(page.locator("#audit-table tr")).to_have_count(1)
        expect(page.locator("#audit-table")).to_contain_text(first["event_id"])
        # Test degraded broker without inventing zero lag or allowing writes.
        broker.available = False
        page.locator("#refresh").click()
        expect(page.locator("#connection")).to_have_text("Broker unavailable")
        expect(page.get_by_role("button", name="Replay", exact=True)).to_be_disabled()
        page.locator('[data-view="producer"]').click()
        expect(page.locator("#publish")).to_be_disabled()
        broker.available = True
        page.locator("#refresh").click()
        expect(page.locator("#publish")).to_be_enabled()
        original_snapshot = store.snapshot

        def unavailable():
            raise RuntimeError("fixture database unavailable")

        store.snapshot = unavailable
        page.locator("#refresh").click()
        expect(page.locator("#connection")).to_have_text("Data unavailable")
        expect(page.locator("#publish")).to_be_disabled()
        store.snapshot = original_snapshot
        page.locator("#refresh").click()
        expect(page.locator("#publish")).to_be_enabled()
        expect(page.locator("#notice-message")).to_have_text("Live data restored.")
        page.locator('[data-view="audit"]').click()
        page.get_by_role("button", name="Inspect", exact=True).click()
        page.set_viewport_size({"width": 390, "height": 844})
        expect(page.get_by_role("dialog")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert page.locator("#event-inspector").evaluate("e=>e.getBoundingClientRect().width <= innerWidth")
        page.locator("#close-inspector").click()
        page.get_by_role("button", name="Disconnect", exact=True).click()
        expect(page.locator("#login")).to_be_visible()
        expect(page.locator("#selected")).to_have_text("")
        assert page.locator("#audit-table tr").count() == 0
        assert not errors
        browser.close()


class GuidedStore(FakeStore):
    """Deterministic fixture model, not a broker/database integration test."""
    def __init__(self):
        super().__init__()
        self.analytics = set()
        self.positions = {}
        self.committed = {g: 0 for g in GROUPS}
        self.duplicates = {g: 0 for g in GROUPS}
        self.crashes = 0

    def set_pause(self, group, paused):
        super().set_pause(group, paused)
        self.broker.catch_up()

    def snapshot(self):
        out = super().snapshot()
        out["counts"]["analytics"] = len(self.analytics)
        for row in out["audit"]:
            row["offset"] = self.positions[row["payload"]["event_id"]]
        for w in out["workers"]:
            w["duplicates"] = self.duplicates[w["consumer"]]
            w["commit_gap_crashes"] = self.crashes if w["consumer"] == "analytics" else 0
        return out


class GuidedBroker:
    def __init__(self, store):
        self.store = store
        self.messages = []
        self.store.broker = self
        self.available = True

    def ready(self):
        if not self.available:
            raise RuntimeError("fixture unavailable")

    def catch_up(self):
        s = self.store
        for g in GROUPS:
            if s.paused[g]:
                continue
            while s.committed[g] < len(self.messages):
                offset = s.committed[g]
                event = self.messages[offset]
                if event is None:
                    s.dead.append({"consumer": g, "partition": 0, "offset": offset,
                                   "reason": "fixture invalid event", "received_at": None})
                elif g == "audit":
                    if event.event_id in s.events:
                        s.duplicates[g] += 1
                    else:
                        s.events[event.event_id] = event
                        s.positions[str(event.event_id)] = offset
                else:
                    if event.event_id in s.analytics:
                        s.duplicates[g] += 1
                    else:
                        s.analytics.add(event.event_id)
                    if s.armed == event.event_id:
                        s.armed = None
                        s.crashes += 1
                        # Fixture models the resulting duplicate delivery only.
                        s.duplicates[g] += 1
                s.committed[g] += 1

    def publish(self, event):
        self.ready()
        self.messages.append(event)
        self.catch_up()
        return {"topic": "deployments.v1", "partition": 0, "offset": len(self.messages)-1}

    def poison(self):
        return self.publish(None)

    def snapshot(self):
        self.ready()
        return {"available": True, "topic": "deployments.v1", "partitions": 3,
                "dlq_records": len(self.store.dead), "groups": {g: {
                    "group_id": f"eventlab-{g}-v1", "lag": len(self.messages)-self.store.committed[g],
                    "partitions": [{"partition": 0, "earliest": 0, "end": len(self.messages),
                                    "committed": self.store.committed[g],
                                    "lag": len(self.messages)-self.store.committed[g], "retention_gap": False}]
                } for g in GROUPS}}


def test_guided_evidence_and_failure():
    store = GuidedStore()
    broker = GuidedBroker(store)
    with TestClient(create_app(store, broker, TOKEN), base_url="http://localhost") as client, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN") or None, headless=True,
                                    args=["--no-sandbox"] if os.environ.get("BROWSER_BIN") else [])
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        open_fixture(page, client)
        page.locator("#token").fill(TOKEN)
        page.get_by_role("button", name="Connect", exact=True).click()
        expect(page.locator("#workspace")).to_be_visible()
        page.locator('[data-view="learn"]').click()
        expect(page.locator("#lesson-run")).to_be_disabled()
        if os.environ.get("LEARNING_SCREENSHOT_PATH"):
            page.screenshot(path=os.environ["LEARNING_SCREENSHOT_PATH"], full_page=True)
        for index, choice in enumerate([1, 0, 2, 1, 2]):
            page.locator("#lesson-list button").nth(index).click()
            page.locator(f'#lesson-choices input[value="{choice}"]').check()
            page.locator("#lesson-run").click()
            # Use Playwright's locator engine, not a nested JavaScript eval.
            # This works under the application's strict script-src 'self' CSP.
            expect(page.locator("#lesson-state")).to_have_text(
                re.compile(r"^(Verified|Needs inspection)$"), timeout=45000)
            assert page.locator("#lesson-state").inner_text() == "Verified", page.locator("#lesson-evidence").inner_text()
        expect(page.locator("#lesson-progress")).to_have_text("5 / 5 verified this session")
        assert not store.paused["analytics"]
        assert store.crashes == 1
        if os.environ.get("EVIDENCE_SCREENSHOT_PATH"):
            page.screenshot(path=os.environ["EVIDENCE_SCREENSHOT_PATH"], full_page=True)
        # A paused group must fail closed, never claim completion on a guess.
        store.set_pause("analytics", True)
        count = len(broker.messages)
        page.locator("#lesson-list button").first.click()
        page.locator('#lesson-choices input[value="1"]').check()
        page.locator("#lesson-run").click()
        expect(page.locator("#lesson-state")).to_have_text("Needs inspection")
        assert len(broker.messages) == count
        store.set_pause("analytics", False)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.get_by_role("button", name="Disconnect", exact=True).click()
        expect(page.locator("#lesson-progress")).to_have_text("0 / 5 verified this session", use_inner_text=False)
        assert not errors
        browser.close()



def test_lesson_status_wait_under_strict_csp():
    """A real browser regression: strict script-src self must remain intact."""
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("BROWSER_BIN") or None, headless=True,
                                    args=["--no-sandbox"] if os.environ.get("BROWSER_BIN") else [])
        page = browser.new_page()
        page.set_content("""<meta http-equiv="Content-Security-Policy" content="script-src 'self'">
            <p id="lesson-state">Running</p>""")
        for terminal_state in ("Verified", "Needs inspection"):
            page.locator("#lesson-state").evaluate("e => e.textContent = 'Running'")
            # DevTools changes the fixture state asynchronously; the waiting
            # assertion must never depend on eval inside the protected page.
            page.evaluate("target => setTimeout(() => { "
                          "document.getElementById('lesson-state').textContent = target }, 100)",
                          terminal_state)
            expect(page.locator("#lesson-state")).to_have_text(
                re.compile(r"^(Verified|Needs inspection)$"), timeout=5000)
            assert page.locator("#lesson-state").inner_text() == terminal_state
        browser.close()
