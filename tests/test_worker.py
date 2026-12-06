from types import SimpleNamespace

import pytest

from eventlab.domain import DeploymentEvent
from eventlab.store import EventConflict
from eventlab.worker import CommitGapCrash, process_record


class Message:
    def __init__(self, event=None):
        self.event = event

    def value(self):
        return self.event.wire() if self.event else b'{"bad":"untrusted input"}'

    def key(self):
        return self.event.key() if self.event else b"bad"

    def partition(self):
        return 2

    def offset(self):
        return 10


class Harness:
    def __init__(self):
        self.calls = []
        self.failed = 0
        self.ack_fails = 0
        self.conflict = False
        self.dead = False
        self.ids = set()
        self.arm = None

    def apply(self, event, partition, offset):
        self.calls.append("db")
        if self.failed:
            self.failed -= 1
            raise OSError("database unavailable")
        if self.conflict:
            raise EventConflict()
        inserted = event.event_id not in self.ids
        if not inserted:
            self.calls.append("duplicate")
        self.ids.add(event.event_id)
        crash = inserted and self.arm == event.event_id
        if crash:
            self.calls.append("crash-arm-consumed")
            self.arm = None
        return inserted, crash

    def recorded_dlq(self, metadata):
        return self.dead

    def dead_letter(self, metadata):
        assert set(metadata) == {"consumer", "topic", "partition", "offset", "reason"}
        self.calls.append("dlq-publish")
        if self.failed:
            self.failed -= 1
            raise OSError("broker unavailable")

    def record_dlq(self, metadata):
        self.dead = True
        self.calls.append("dlq-db")

    def commit(self, message, asynchronous):
        assert asynchronous is False
        self.calls.append("commit")
        if self.ack_fails:
            self.ack_fails -= 1
            return [SimpleNamespace(error="failed")]
        return [SimpleNamespace(error=None)]


def valid():
    return DeploymentEvent(service="opsboard", revision="abcdef0", event_type="deployment.started")


def process(h, event):
    process_record(h, h, h, Message(event), "audit", sleep=lambda _: None)


def test_db_before_commit():
    h = Harness()
    process(h, valid())
    assert h.calls == ["db", "commit"]


def test_retry_transient_database_error():
    h = Harness()
    h.failed = 2
    process(h, valid())
    assert h.calls == ["db", "db", "db", "commit"]


def test_retry_exhaustion_does_not_commit():
    h = Harness()
    h.failed = 4
    with pytest.raises(RuntimeError):
        process(h, valid())
    assert "commit" not in h.calls


def test_commit_failure_replays_idempotently():
    h = Harness()
    h.ack_fails = 1
    process(h, valid())
    assert h.calls == ["db", "commit", "db", "duplicate", "commit"]
    assert len(h.ids) == 1


def test_invalid_message_dlq_before_commit():
    h = Harness()
    process(h, None)
    assert h.calls == ["dlq-publish", "dlq-db", "commit"]


def test_dlq_unavailable_never_commits():
    h = Harness()
    h.failed = 4
    with pytest.raises(RuntimeError):
        process(h, None)
    assert h.calls == ["dlq-publish"] * 4


def test_dlq_retry_after_commit_failure_does_not_publish_again():
    h = Harness()
    h.ack_fails = 1
    process(h, None)
    assert h.calls == ["dlq-publish", "dlq-db", "commit", "commit"]


def test_event_id_conflict_quarantined():
    h = Harness()
    h.conflict = True
    process(h, valid())
    assert h.calls == ["db", "dlq-publish", "dlq-db", "commit"]


def test_commit_gap_exits_without_offset_then_redelivery_deduplicates():
    h, e = Harness(), valid()
    h.arm = e.event_id
    with pytest.raises(CommitGapCrash):
        process_record(h, h, h, Message(e), "analytics", sleep=lambda _: None)
    assert h.calls == ["db", "crash-arm-consumed"]
    process_record(h, h, h, Message(e), "analytics", sleep=lambda _: None)
    assert h.calls == ["db", "crash-arm-consumed", "db", "duplicate", "commit"]
    assert len(h.ids) == 1


def test_unexpected_programming_error_is_not_retried(monkeypatch):
    h = Harness()
    sleeps = []

    def broken(*_args):
        raise TypeError("unexpected programming error")

    monkeypatch.setattr(h, "apply", broken)
    with pytest.raises(TypeError, match="unexpected programming error"):
        process_record(h, h, h, Message(valid()), "audit", sleep=sleeps.append)
    assert not sleeps
    assert "commit" not in h.calls
