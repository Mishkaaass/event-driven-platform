"""Versioned event contract; no free-text credentials or production payloads."""

import json
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TOPIC = "deployments.v1"
DLQ = "deployments.dlq.v1"
PARTITIONS = 3
GROUPS = ("audit", "analytics")
SERVICES = ("opsboard", "terraform-lab", "observability", "event-platform")
EVENT_TYPES = (
    "deployment.started",
    "deployment.succeeded",
    "deployment.failed",
    "deployment.rolled_back",
)
MAX_EVENT_BYTES = 8192


class DeploymentEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1] = 1
    event_id: UUID = Field(default_factory=uuid4)
    deployment_id: UUID = Field(default_factory=uuid4)
    event_type: Literal[
        "deployment.started", "deployment.succeeded", "deployment.failed",
        "deployment.rolled_back"
    ]
    service: Literal["opsboard", "terraform-lab", "observability", "event-platform"]
    environment: Literal["staging", "production-lab"] = "staging"
    revision: str = Field(pattern=r"^[0-9a-f]{7,40}$", min_length=7, max_length=40)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000, strict=True)

    @field_validator("occurred_at")
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must have a timezone")
        return value.astimezone(timezone.utc)

    @field_validator("schema_version", mode="before")
    @classmethod
    def exact_schema_version(cls, value):
        if type(value) is not int or value != 1:
            raise ValueError("unsupported schema version")
        return value

    @model_validator(mode="after")
    def duration_contract(self):
        if (self.event_type == "deployment.started") != (self.duration_ms is None):
            raise ValueError("started has no duration; terminal events require duration_ms")
        return self

    def payload(self) -> dict:
        return self.model_dump(mode="json")

    def wire(self) -> bytes:
        return self.model_dump_json().encode("utf-8")

    def key(self) -> bytes:
        return str(self.deployment_id).encode("ascii")


def decode_event(raw: bytes | None, key: bytes | None) -> DeploymentEvent:
    if raw is None or len(raw) > MAX_EVENT_BYTES:
        raise ValueError("invalid event size")
    # Producers must supply an explicit complete envelope; defaults are for API creation only.
    def unique_keys(pairs):
        result = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("duplicate JSON key")
            result[name] = value
        return result

    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys)
    if not isinstance(data, dict) or set(data) != set(DeploymentEvent.model_fields):
        raise ValueError("incomplete event envelope")
    event = DeploymentEvent.model_validate(data)
    if key != event.key():
        raise ValueError("partition key must match deployment_id")
    return event
