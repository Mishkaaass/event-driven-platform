"""Independent at-least-once consumers with transactional idempotent projections."""

import argparse
import logging
import signal
import time

from .broker import Broker
from .domain import GROUPS, TOPIC, decode_event
from .errors import BACKEND_ERRORS
from .store import EventConflict, Store

LOG = logging.getLogger("eventlab.worker")


class CommitGapCrash(RuntimeError):
    """A one-shot lab failure after durable DB commit, before Kafka offset commit."""


def process_record(store, broker, consumer, message, group, sleep=time.sleep):
    """Retry infrastructure failures, never skip an uncommitted record on exhaustion."""
    metadata = {"consumer": group, "topic": TOPIC, "partition": message.partition(),
                "offset": message.offset(), "reason": "invalid_schema_or_key"}
    try:
        event = decode_event(message.value(), message.key())
    except (ValueError, TypeError, UnicodeError, RecursionError):
        event = None

    for attempt in range(4):
        try:
            if event is not None:
                try:
                    _, crash = store.apply(event, message.partition(), message.offset())
                    if crash:
                        LOG.warning("lab commit-gap: durable row saved; exiting before offset commit")
                        raise CommitGapCrash("intentional one-shot lab crash")
                except EventConflict:
                    metadata["reason"] = "event_id_conflict"
                    event = None
            if event is None and not store.recorded_dlq(metadata):
                # Never store raw invalid input, which might contain secrets.
                broker.dead_letter(metadata)
                store.record_dlq(metadata)
            # Synchronous Kafka commit occurs only after the durable side effect.
            offsets = consumer.commit(message=message, asynchronous=False)
            if offsets and any(p.error is not None for p in offsets):
                raise RuntimeError("offset commit failed")
            return
        except CommitGapCrash:
            raise
        except BACKEND_ERRORS as exc:
            LOG.warning("consumer=%s partition=%s offset=%s attempt=%s error_class=%s",
                        group, message.partition(), message.offset(), attempt + 1, type(exc).__name__)
            if attempt == 3:
                # Exit, allowing a restart/rebalance to redeliver the record.
                raise RuntimeError("processing retries exhausted; offset not confirmed") from None
            sleep(0.5 * 2 ** attempt)


def run(group):
    broker, store = Broker(), Store(group)
    broker.ready()
    store.ready()
    consumer = broker.consumer(group)
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    next_heartbeat = 0.0
    desired = False
    applied = None
    assignment = None

    def rebalanced(_consumer, _partitions):
        nonlocal applied, assignment
        applied = None
        assignment = None

    consumer.subscribe([TOPIC], on_assign=rebalanced, on_revoke=rebalanced, on_lost=rebalanced)
    try:
        while not stopping:
            if time.monotonic() >= next_heartbeat:
                desired = store.heartbeat(bool(applied))
                next_heartbeat = time.monotonic() + 1
            parts = consumer.assignment()
            signature = tuple((p.topic, p.partition) for p in parts)
            if parts and (applied != desired or signature != assignment):
                (consumer.pause if desired else consumer.resume)(parts)
                applied, assignment = desired, signature
                store.heartbeat(applied)
            msg = consumer.poll(0.25)
            if msg is None:
                continue
            if msg.error():
                # An error is not a data record; no commit.
                LOG.warning("broker poll error code=%s", msg.error().code())
                continue
            process_record(store, broker, consumer, msg, group)
    finally:
        consumer.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("group", choices=GROUPS)
    run(parser.parse_args().group)
