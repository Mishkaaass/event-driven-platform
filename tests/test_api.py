from conftest import FakeBroker, FakeStore
from fastapi.testclient import TestClient

from eventlab.api import create_app

TOKEN = "a" * 64  # test fixture, never a runtime credential
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def client():
    store = FakeStore()
    broker = FakeBroker(store)
    return TestClient(create_app(store, broker, TOKEN), base_url="http://localhost"), store, broker


def test_auth_and_host_boundary():
    c, _, _ = client()
    assert c.get("/api/state").status_code == 401
    assert c.get("/api/state", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/api/state", headers=AUTH).status_code == 200
    assert c.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert c.get("/openapi.json").status_code == 404


def test_static_and_csp():
    c, _, _ = client()
    r = c.get("/")
    assert r.status_code == 200
    assert "Engineering Studio" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"
    assert c.get("/assets/studio.js").status_code == 200
    assert c.get("/assets/../../requirements.txt").status_code == 404


def test_publish_replay_and_pause():
    c, store, broker = client()
    body = {"service": "opsboard", "event_type": "deployment.started", "revision": "a1b2c3d"}
    r = c.post("/api/events", json=body, headers=AUTH)
    assert r.status_code == 201
    event_id = r.json()["event"]["event_id"]
    rr = c.post(f"/api/replay/{event_id}", headers=AUTH)
    assert rr.status_code == 201
    assert broker.messages[0] == broker.messages[1]
    assert len(store.events) == 1
    assert c.post("/api/consumers/analytics/pause", json={"paused": True}, headers=AUTH).status_code == 200
    assert store.paused["analytics"]
    assert c.post("/api/consumers/analytics/pause", json={"paused": "true"}, headers=AUTH).status_code == 422
    assert c.post("/api/consumers/db/pause", json={"paused": True}, headers=AUTH).status_code == 422


def test_invalid_payload_redacted_and_size_limited():
    c, _, broker = client()
    r = c.post("/api/events", json={"secret": "fixture-value-to-redact"}, headers=AUTH)
    assert r.status_code == 422 and "fixture-value-to-redact" not in r.text
    assert c.post("/api/events", content=b"x" * 16385, headers=AUTH).status_code == 413
    assert not broker.messages


def test_outage_is_not_false_success_or_zero_lag():
    c, _, broker = client()
    broker.available = False
    assert c.get("/readyz").status_code == 503
    state = c.get("/api/state", headers=AUTH).json()
    assert state["broker"]["available"] is False
    assert state["broker"]["groups"] == {}
    r = c.post("/api/events", json={"service": "opsboard", "event_type": "deployment.started", "revision": "abcdef0"}, headers=AUTH)
    assert r.status_code == 503
    metrics = c.get("/metrics").text
    assert "eventlab_broker_available 0" in metrics
    assert 'eventlab_consumer_lag{consumer=' not in metrics


def test_commit_gap_requires_auth_and_single_arm():
    c, store, broker = client()
    assert c.post("/api/drills/commit-gap").status_code == 401
    response = c.post("/api/drills/commit-gap", headers=AUTH)
    assert response.status_code == 201
    assert response.json()["event"]["event_type"] == "deployment.succeeded"
    assert str(store.armed) == response.json()["event"]["event_id"]
    assert c.post("/api/drills/commit-gap", headers=AUTH).status_code == 409
    assert len(broker.messages) == 1


def test_commit_gap_disarms_on_unconfirmed_publish():
    c, store, broker = client()
    broker.available = False
    assert c.post("/api/drills/commit-gap", headers=AUTH).status_code == 503
    assert store.armed is None


def test_mutating_origin_denied_even_with_token():
    c, _, broker = client()
    assert c.post("/api/drills/poison", headers={**AUTH, "Origin": "https://other.example"}).status_code == 403
    assert not broker.messages


def test_backend_failure_redacts_exception(monkeypatch, caplog):
    c, _, broker = client()

    def unavailable(_event):
        raise OSError("synthetic-sensitive-detail")

    monkeypatch.setattr(broker, "publish", unavailable)
    response = c.post("/api/events", json={"service": "opsboard", "event_type": "deployment.started",
                                           "revision": "abcdef0"}, headers=AUTH)
    assert response.status_code == 503
    assert "synthetic-sensitive-detail" not in response.text
    assert "synthetic-sensitive-detail" not in caplog.text
