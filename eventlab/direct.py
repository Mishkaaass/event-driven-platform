"""Second real Kafka producer, independent of FastAPI and PostgreSQL.

Run only via the dedicated lab's one-off topics container, with no host port
or database credentials. It creates synthetic deployment events only.
"""
import json
from uuid import uuid4

from .broker import Broker
from .domain import DeploymentEvent


def publish_lifecycle(broker):
    deployment = uuid4()
    receipts = []
    for kind, duration in (("deployment.started", None), ("deployment.succeeded", 875)):
        event = DeploymentEvent(deployment_id=deployment, service="event-platform",
                                event_type=kind, revision="d1ec700", duration_ms=duration)
        receipts.append({"event": event.payload(), "position": broker.publish(event), "acknowledged": True})
    return receipts


def main():
    broker = Broker()
    broker.ready()
    print(json.dumps(publish_lifecycle(broker)))


if __name__ == "__main__":
    main()
