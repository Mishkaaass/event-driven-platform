#!/usr/bin/env python3
"""Producer example for a pre-created JSON event file; no remote endpoint or token argument."""
import argparse
import json
from pathlib import Path

from lab import read_state
from verify import call

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("event", type=Path, help="complete event envelope; reuse same file for an uncertain acknowledgment")
    args = p.parse_args()
    with args.event.open("rb") as f:
        raw = f.read(8193)
    if len(raw) > 8192:
        raise SystemExit("Event exceeds lab size limit")
    data = json.loads(raw)
    required = {"schema_version", "event_id", "deployment_id", "event_type", "service", "environment", "revision", "occurred_at", "duration_ms"}
    if not isinstance(data, dict) or set(data) != required:
        raise SystemExit("Use a complete immutable event envelope")
    print(json.dumps(call("/api/events", read_state()["LAB_TOKEN"], data, "POST", 201), indent=2))
