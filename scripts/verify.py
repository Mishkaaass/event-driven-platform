#!/usr/bin/env python3
"""Real integration drill against the running local stack, with explicit checks."""
import argparse
import base64
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

from lab import Docker, read_state

BASE = "http://127.0.0.1:18004"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def check(condition, label):
    if not condition:
        raise RuntimeError(label)


def call(path, token, data=None, method="GET", expected=200):
    headers = {"Authorization": "Bearer " + token}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
                                     headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=30) as response:
            check(response.status == expected, "unexpected HTTP status")
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == expected:
            return None
        raise RuntimeError(f"{path}: HTTP {exc.code}") from None


def event(kind, deployment):
    return {"schema_version": 1, "event_id": str(uuid4()), "deployment_id": deployment,
            "service": "event-platform", "environment": "staging", "event_type": kind,
            "revision": "a1b2c3d", "duration_ms": None if kind.endswith("started") else 1200,
            "occurred_at": datetime.now(timezone.utc).isoformat()}


def local_json(base, path, headers=None, data=None):
    request = urllib.request.Request(base + path, headers=headers or {},
                                     data=None if data is None else json.dumps(data).encode())
    with OPENER.open(request, timeout=15) as response:
        return json.load(response)


def wait_alert(name, firing, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            result = local_json("http://127.0.0.1:19004", "/api/v1/alerts")
            check(result["status"] == "success", "Prometheus alert query failed")
            matching = [x for x in result["data"]["alerts"] if x["labels"]["alertname"] == name]
            if (firing and any(x["state"] == "firing" for x in matching)) or (not firing and not matching):
                print(f"PASS: real Prometheus alert {name} {'firing' if firing else 'resolved'}", flush=True)
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(2)
    raise RuntimeError("Prometheus alert state not verified: " + name)


def verify_monitoring(password):
    query = urllib.parse.urlencode({"query": 'eventlab_consumer_lag{consumer="analytics"}'})
    end = time.monotonic() + 60
    while time.monotonic() < end:
        try:
            samples = local_json("http://127.0.0.1:19004", "/api/v1/query?" + query)["data"]["result"]
            if samples and float(samples[0]["value"][1]) == 0:
                break
        except (OSError, KeyError, ValueError):
            pass
        time.sleep(2)
    else:
        raise RuntimeError("fresh zero-lag Prometheus sample not verified")
    auth = {"Authorization": "Basic " + base64.b64encode(("admin:" + password).encode()).decode(),
            "Content-Type": "application/json"}
    grafana = "http://127.0.0.1:13004"
    dashboard = local_json(grafana, "/api/dashboards/uid/event-engineering", auth)
    check(dashboard["dashboard"]["uid"] == "event-engineering", "Grafana dashboard not provisioned")
    result = local_json(grafana, "/api/ds/query", auth, {
        "from": "now-5m", "to": "now", "queries": [{"refId": "A", "expr": "eventlab_unique_events",
        "datasource": {"type": "prometheus", "uid": "eventlab-prom"}, "instant": True, "range": False,
        "intervalMs": 5000, "maxDataPoints": 100}]})
    frames = result["results"]["A"]["frames"]
    check(any(frame.get("data", {}).get("values") for frame in frames), "Grafana returned no real metric data")
    print("PASS: provisioned Grafana dashboard executes a real Prometheus query")


def verify(token, outage=False, linux_sudo=False):
    def get():
        return call("/api/state", token)

    def publish(data):
        result = call("/api/events", token, data, "POST", 201)
        check(result["acknowledged"] is True and result["event"]["event_id"] == data["event_id"],
              "producer did not acknowledge expected event")
        return result["position"]

    def pause(value):
        call("/api/consumers/analytics/pause", token, {"paused": value}, "POST")

    def worker(state, name):
        return next(w for w in state["workers"] if w["consumer"] == name)

    def lag(state, name):
        return state["broker"].get("groups", {}).get(name, {}).get("lag")

    def wait(predicate, message, timeout=100):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                state = get()
                if predicate(state):
                    print("PASS: " + message, flush=True)
                    return state
            except (OSError, RuntimeError):
                pass
            time.sleep(2)
        raise RuntimeError("timed out: " + message)

    call("/api/state", "invalid-lab-token", expected=401)
    print("PASS: missing/invalid authorization rejected")
    initial = wait(lambda s: s["broker"]["available"] and all(worker(s, g)["online"] for g in ("audit", "analytics")),
                   "both independent workers online")
    check(not any(w["pause_requested"] for w in initial["workers"]), "resume consumers before starting verify")
    bootstrap = event("deployment.started", str(uuid4()))
    publish(bootstrap)
    initial = wait(lambda s: all(lag(s, g) == 0 for g in ("audit", "analytics")) and
                   any(row["payload"]["event_id"] == bootstrap["event_id"] for row in s["audit"]),
                   "bootstrap event consumed; both independent groups caught up")
    before = initial["counts"]
    dlq_before = initial["broker"]["dlq_records"]
    dep = str(uuid4())
    first, last = event("deployment.started", dep), event("deployment.succeeded", dep)
    paused = False
    stopped = False
    docker = Docker(linux_sudo)
    values = read_state()
    docker.policy(values)

    def analytics_container():
        ids = docker.compose(values, "ps", "-q", "analytics", capture=True).split()
        check(len(ids) == 1, "expected exactly one analytics container")
        return ids[0], int(docker.run("inspect", "--format", "{{.RestartCount}}", ids[0], capture=True).strip())

    try:
        pause(True)
        paused = True
        wait(lambda s: worker(s, "analytics")["paused"], "analytics pause applied by worker")
        p1, p2 = publish(first), publish(last)
        check(p1["partition"] == p2["partition"] and p2["offset"] > p1["offset"], "partition key ordering failed")
        print("PASS: same deployment key gives ordered records in one partition")
        wait(lambda s: s["counts"]["audit"] == before["audit"] + 2 and
             s["counts"]["analytics"] == before["analytics"] and
             lag(s, "analytics") is not None and lag(s, "analytics") >= 2,
             "audit advances while paused analytics accumulates actual broker lag")
        wait_alert("AnalyticsBacklog", True)
        pause(False)
        paused = False
        done = wait(lambda s: s["counts"]["audit"] == before["audit"] + 2 and
                    s["counts"]["analytics"] == before["analytics"] + 2 and
                    all(lag(s, g) == 0 for g in ("audit", "analytics")),
                    "analytics resumed, both projections caught up")
        wait_alert("AnalyticsBacklog", False)
        duplicates = {g: worker(done, g)["duplicates"] for g in ("audit", "analytics")}
        replay = call("/api/replay/" + first["event_id"], token, method="POST", expected=201)
        check(replay["position"]["partition"] == p1["partition"] and replay["position"]["offset"] > p2["offset"],
              "replay did not append a fresh Kafka record")
        wait(lambda s: s["counts"]["audit"] == done["counts"]["audit"] and
             s["counts"]["analytics"] == done["counts"]["analytics"] and
             all(worker(s, g)["duplicates"] > duplicates[g] and lag(s, g) == 0 for g in duplicates),
             "replayed ID is deduplicated by both independent projections")
        bad = call("/api/drills/poison", token, method="POST", expected=201)["position"]
        wait(lambda s: s["counts"]["dlq"] == before["dlq"] + 2 and
             s["broker"].get("dlq_records", 0) >= dlq_before + 2 and
             {x["consumer"] for x in s["dead_letters"] if x["partition"] == bad["partition"] and x["offset"] == bad["offset"]} == {"audit", "analytics"},
             "both consumers acknowledge and persist DLQ evidence for poison record")
        publish(event("deployment.failed", str(uuid4())))
        done = wait(lambda s: s["counts"]["audit"] == before["audit"] + 3 and
                    s["counts"]["analytics"] == before["analytics"] + 3 and
                    all(lag(s, g) == 0 for g in ("audit", "analytics")),
                    "valid event after poison record reaches both projections")
        previous = worker(done, "analytics")
        container_before, restart_before = analytics_container()
        gap = call("/api/drills/commit-gap", token, method="POST", expected=201)
        check(gap["acknowledged"] and gap["position"]["topic"] == "deployments.v1", "commit-gap event unconfirmed")
        done = wait(lambda s: s["counts"]["audit"] == before["audit"] + 4 and
                    s["counts"]["analytics"] == before["analytics"] + 4 and
                    worker(s, "analytics")["commit_gap_crashes"] == previous["commit_gap_crashes"] + 1 and
                    worker(s, "analytics")["duplicates"] > previous["duplicates"] and
                    worker(s, "analytics")["online"] and not worker(s, "analytics")["commit_gap_armed"] and
                    all(lag(s, g) == 0 for g in ("audit", "analytics")),
                    "actual DB-commit / Kafka-offset crash, restart and idempotent redelivery", timeout=150)
        container_after, restart_after = analytics_container()
        check(container_before == container_after and restart_after > restart_before,
              "Docker restart evidence does not confirm a real commit-gap process failure")
        print("PASS: actual Docker restart counter increased")
        direct_before = done["counts"]
        receipts = json.loads(docker.compose(values, "run", "--rm", "--no-deps", "-T", "topics",
                                             "python", "-m", "eventlab.direct", capture=True))
        check(len(receipts) == 2 and all(x["acknowledged"] for x in receipts), "direct producer not acknowledged")
        check(receipts[0]["position"]["partition"] == receipts[1]["position"]["partition"] and
              receipts[1]["position"]["offset"] > receipts[0]["position"]["offset"], "direct producer ordering failed")
        done = wait(lambda s: s["counts"]["audit"] == direct_before["audit"] + 2 and
                    s["counts"]["analytics"] == direct_before["analytics"] + 2 and
                    all(lag(s, g) == 0 for g in ("audit", "analytics")),
                    "independent Kafka producer works without the HTTP API")
        if outage:
            stopped = True
            docker.compose(values, "stop", "analytics")
            publish(event("deployment.succeeded", str(uuid4())))
            wait(lambda s: not worker(s, "analytics")["online"] and
                 s["counts"]["audit"] == done["counts"]["audit"] + 1 and
                 s["counts"]["analytics"] == done["counts"]["analytics"],
                 "process outage leaves producer and audit available")
            docker.compose(values, "start", "analytics")
            stopped = False
            wait(lambda s: worker(s, "analytics")["online"] and lag(s, "analytics") == 0 and
                 s["counts"]["analytics"] == done["counts"]["analytics"] + 1,
                 "restarted worker resumes persisted offsets and catches up")
        with OPENER.open(BASE + "/metrics", timeout=30) as response:
            body = response.read().decode()
            check("eventlab_consumer_lag" in body and "eventlab_dead_letters" in body, "metrics missing")
        verify_monitoring(read_state()["LAB_GRAFANA_PASSWORD"])
        print("ALL REAL INTEGRATION CHECKS PASSED")
    finally:
        if stopped:
            docker.compose(values, "start", "analytics", check=False)
        if paused:
            try:
                pause(False)
            except (OSError, RuntimeError):
                print("WARN: explicitly resume analytics in the Studio", file=sys.stderr)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--outage", action="store_true", help="also stop/restart this lab's analytics container")
    p.add_argument("--linux-sudo", action="store_true")
    args = p.parse_args()
    print("Adds synthetic events to this dedicated lab. Do not publish concurrently during the test.")
    verify(read_state()["LAB_TOKEN"], args.outage, args.linux_sudo)
