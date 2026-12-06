from eventlab.direct import publish_lifecycle
from eventlab.domain import decode_event


class RecordingBroker:
    def __init__(self):
        self.records = []

    def publish(self, event):
        self.records.append((event.key(), event.wire()))
        return {"topic": "deployments.v1", "partition": 2, "offset": len(self.records) - 1}


def test_direct_producer_same_deployment_key_distinct_event_ids():
    broker = RecordingBroker()
    receipts = publish_lifecycle(broker)
    first, last = [decode_event(value, key) for key, value in broker.records]
    assert first.deployment_id == last.deployment_id
    assert first.event_id != last.event_id
    assert first.event_type == "deployment.started"
    assert last.event_type == "deployment.succeeded"
    assert all(r["acknowledged"] for r in receipts)
