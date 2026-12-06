import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from eventlab.domain import DeploymentEvent, decode_event


def make(**kwargs):
    return DeploymentEvent.model_validate({"service": "opsboard", "event_type": "deployment.started",
                                           "revision": "1234567", **kwargs})


def test_roundtrip_and_key():
    event = make()
    assert decode_event(event.wire(), event.key()) == event
    assert make(deployment_id=event.deployment_id).key() == event.key()


@pytest.mark.parametrize("fields", [
    {"schema_version": 2}, {"schema_version": True}, {"schema_version": "1"},
    {"revision": "$(whoami)"}, {"service": "other"}, {"environment": "production"},
    {"event_type": "deployment.succeeded"}, {"duration_ms": 5},
    {"event_type": "deployment.failed", "duration_ms": -1},
    {"event_type": "deployment.failed", "duration_ms": "15"},
    {"occurred_at": "2026-01-01T00:00:00"}, {"secret": "not allowed"},
])
def test_reject_invalid_contract(fields):
    with pytest.raises(ValidationError):
        make(**fields)


def test_terminal_event():
    e = make(event_type="deployment.failed", duration_ms=100)
    assert e.duration_ms == 100


def test_wrong_key_rejected():
    e = make()
    with pytest.raises(ValueError):
        decode_event(e.wire(), str(uuid4()).encode())


@pytest.mark.parametrize("raw", [b"{}", b"null", b"[]", b"\xff", b"x" * 8193, None])
def test_incomplete_or_bad_wire(raw):
    with pytest.raises(ValueError):
        decode_event(raw, b"key")


def test_duplicate_json_keys_rejected():
    e = make()
    raw = e.wire().decode().replace('"schema_version":1', '"schema_version":1,"schema_version":1')
    with pytest.raises(ValueError):
        decode_event(raw.encode(), e.key())


def test_required_wire_fields():
    e = make()
    data = e.payload()
    del data["event_id"]
    with pytest.raises(ValueError):
        decode_event(json.dumps(data).encode(), e.key())
