#!/usr/bin/env python3
"""Hosted Linux browser acceptance against the actual running stack."""
import json
import os
import re
import time

from playwright.sync_api import expect, sync_playwright

from lab import read_state
from verify import call


def main():
    token = read_state()["LAB_TOKEN"]
    # Existing lab data are retained. Establish a stable, caught-up baseline
    # for each independent consumer before adding any synthetic records.
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        state = call("/api/state", token)
        if any(w["pause_requested"] for w in state["workers"]):
            raise RuntimeError("Resume paused consumers in Reliability before browser verification")
        if (state["broker"]["available"] and all(w["online"] for w in state["workers"]) and
                all(state["broker"]["groups"].get(g, {}).get("lag") == 0 for g in ("audit", "analytics"))):
            baseline = state["counts"]
            break
        time.sleep(1)
    else:
        raise RuntimeError("Both consumers must be online and caught up; run scripts/verify.py first")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, executable_path=os.environ.get("BROWSER_BIN") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto("http://127.0.0.1:18004/", wait_until="networkidle")
        page.locator("#token").fill(token)
        page.get_by_role("button", name="Connect", exact=True).click()
        expect(page.locator("#workspace")).to_be_visible(timeout=30000)
        page.locator('[data-view="producer"]').click()
        page.locator("#publish").click()
        expect(page.locator("#notice")).to_contain_text("Lifecycle acknowledged", timeout=30000)
        receipts = json.loads(page.locator("#receipt").inner_text())
        assert len(receipts) == 2 and all(r["acknowledged"] for r in receipts)
        event_id = receipts[-1]["event"]["event_id"]
        page.locator('[data-view="audit"]').click()
        page.locator("#audit-filter").fill(event_id)
        expect(page.locator("#audit-table")).to_contain_text(event_id, timeout=60000)
        page.get_by_role("button", name="Inspect", exact=True).click()
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.locator("#inspect-id")).to_have_text(event_id)
        position = receipts[-1]["position"]
        expect(page.locator("#inspect-position")).to_have_text(f"{position['partition']} / {position['offset']}")
        assert json.loads(page.locator("#selected").inner_text()) == receipts[-1]["event"]
        # The live inspector survives the automatic snapshot refresh.
        page.wait_for_timeout(4000)
        expect(page.get_by_role("dialog")).to_be_visible()
        expect(page.locator("#inspect-id")).to_have_text(event_id)
        page.keyboard.press("Escape")
        expect(page.get_by_role("dialog")).not_to_be_visible()
        expect(page.locator("#selected")).to_have_text("")
        page.locator("#audit-type").select_option("deployment.started")
        expect(page.locator("#audit-table")).to_contain_text("No matching events")
        page.locator("#audit-type").select_option("deployment.succeeded")
        expect(page.locator("#audit-table")).to_contain_text(event_id)
        page.locator("#audit-type").select_option("")
        replay_baseline = call("/api/state", token)
        page.get_by_role("button", name="Replay", exact=True).click()
        expect(page.locator("#notice")).to_contain_text("Replayed original event", timeout=30000)
        # Verify both real consumers advance their duplicate counters without adding rows.
        deadline = time.monotonic() + 65
        before = {w["consumer"]: w["duplicates"] for w in replay_baseline["workers"]}
        while time.monotonic() < deadline:
            current = call("/api/state", token)
            if all(w["duplicates"] > before[w["consumer"]] for w in current["workers"]):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Both consumers did not deduplicate replay")
        assert current["counts"]["audit"] == baseline["audit"] + 2
        assert current["counts"]["analytics"] == baseline["analytics"] + 2
        print("PASS: real Event Explorer inspect, refresh, filter, replay and consumer deduplication", flush=True)
        page.locator('[data-view="overview"]').click()
        expect(page.locator("#kpi-audit")).to_have_text(f"{baseline['audit'] + 2:,}", timeout=30000)
        page.locator('[data-view="reliability"]').click()
        crash_count = next(w["commit_gap_crashes"] for w in call("/api/state", token)["workers"]
                           if w["consumer"] == "analytics")
        assert crash_count >= 1
        expect(page.locator("#gap-count")).to_have_text(f"{crash_count:,}")
        page.locator('[data-view="learn"]').click()
        expect(page.locator("#lesson-title")).to_have_text("From event to evidence")
        for index, choice in enumerate([1, 0, 2, 1, 2]):
            page.locator("#lesson-list button").nth(index).click()
            expect(page.locator("#lesson-run")).to_be_disabled()
            page.locator(f'#lesson-choices input[value="{choice}"]').check()
            page.locator("#lesson-run").click()
            # Use Playwright's locator engine, not a nested JavaScript eval.
            # This works under the application's strict script-src 'self' CSP.
            expect(page.locator("#lesson-state")).to_have_text(
                re.compile(r"^(Verified|Needs inspection)$"), timeout=240000)
            assert page.locator("#lesson-state").inner_text() == "Verified", (
                f"Guided experiment {index + 1}: " + page.locator("#lesson-evidence").inner_text())
            print(f"PASS: live guided experiment {index + 1}", flush=True)
        expect(page.locator("#lesson-progress")).to_have_text("5 / 5 verified this session")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.get_by_role("button", name="Disconnect", exact=True).click()
        expect(page.locator("#login")).to_be_visible()
        assert page.evaluate("localStorage.length === 0 && sessionStorage.length === 0")
        assert not errors
        browser.close()
    print("PASS: actual browser learner path, all five guided experiments, Kafka acknowledgment and durable audit record")


if __name__ == "__main__":
    main()
