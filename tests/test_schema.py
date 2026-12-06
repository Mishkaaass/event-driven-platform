import json
from pathlib import Path

from eventlab.domain import DeploymentEvent, decode_event

ROOT = Path(__file__).resolve().parents[1]


def test_wire_schema_matches_complete_envelope():
    schema = json.loads((ROOT / "docs/deployment-event.v1.schema.json").read_text())
    assert set(schema["required"]) == set(DeploymentEvent.model_fields)
    assert schema["additionalProperties"] is False
    assert schema["properties"]["schema_version"]["const"] == 1
    example = (ROOT / "docs/example-event.json").read_bytes()
    event = DeploymentEvent.model_validate_json(example)
    assert decode_event(example, event.key()) == event
