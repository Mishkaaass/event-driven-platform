"""Deterministic test doubles, never presented as real Kafka or PostgreSQL evidence."""
from eventlab.domain import GROUPS


class FakeStore:
    def __init__(self):
        self.events = {}
        self.paused = {g: False for g in GROUPS}
        self.dead = []
        self.armed = None

    def ready(self):
        pass

    def event(self, event_id):
        return self.events.get(event_id)

    def arm_commit_gap(self, event_id):
        if self.armed is not None or self.paused["analytics"]:
            return False
        self.armed = event_id
        return True

    def disarm_commit_gap(self, event_id):
        if self.armed == event_id:
            self.armed = None

    def set_pause(self, group, paused):
        self.paused[group] = paused

    def snapshot(self):
        events = list(self.events.values())
        counts = {kind: sum(e.event_type == "deployment." + kind for e in events)
                  for kind in ("started", "succeeded", "failed", "rolled_back")}
        durations = [e.duration_ms for e in events if e.duration_ms is not None]
        counts.update(deployments=len({e.deployment_id for e in events}),
                      avg_duration_ms=sum(durations)/len(durations) if durations else None)
        services = [{"service": service, "events": sum(e.service == service for e in events)}
                    for service in sorted({e.service for e in events})]
        return {"counts": {"audit": len(self.events), "analytics": len(self.events), "dlq": len(self.dead)},
                "analytics": counts, "services": services,
                "audit": [{"payload": e.payload(), "partition": 0, "offset": i, "received_at": e.occurred_at}
                          for i, e in enumerate(self.events.values())], "dead_letters": self.dead,
                "workers": [{"consumer": g, "online": True, "duplicates": 0, "paused": self.paused[g],
                             "pause_requested": self.paused[g], "heartbeat": None,
                             "commit_gap_crashes": 0, "commit_gap_armed": g == "analytics" and self.armed is not None} for g in GROUPS]}


class FakeBroker:
    def __init__(self, store):
        self.store = store
        self.messages = []
        self.available = True

    def ready(self):
        if not self.available:
            raise RuntimeError("unavailable")

    def publish(self, event):
        self.ready()
        self.messages.append(event.wire())
        self.store.events[event.event_id] = event
        return {"topic": "deployments.v1", "partition": 0, "offset": len(self.messages) - 1}

    def poison(self):
        return {"topic": "deployments.v1", "partition": 1, "offset": 0}

    def snapshot(self):
        self.ready()
        return {"available": True, "topic": "deployments.v1", "partitions": 3,
                "groups": {g: {"group_id": f"eventlab-{g}-v1", "lag": 0, "partitions": []} for g in GROUPS}}
