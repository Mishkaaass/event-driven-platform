import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import lab


@pytest.fixture
def state(monkeypatch, tmp_path):
    monkeypatch.setattr(lab, "STATE", tmp_path / ".lab")
    monkeypatch.setattr(lab, "ENVFILE", lab.STATE / "runtime.env")
    return lab.STATE


def test_initial_state_is_private_stable_and_project_scoped(state):
    first = lab.initial_state()
    assert first == lab.initial_state()
    assert first["LAB_APP_IMAGE"] == first["LAB_PROJECT"] + "-app:local"
    assert first["LAB_KAFKA_IMAGE"] == first["LAB_PROJECT"] + "-kafka:local"
    assert len({first[k] for k in lab.SECRET_KEYS}) == len(lab.SECRET_KEYS)
    if os.name == "posix":
        assert state.stat().st_mode & 0o777 == 0o700
        assert lab.ENVFILE.stat().st_mode & 0o777 == 0o600


def test_operation_lock_excludes_parallel_launcher(state):
    with (
        lab.operation_lock(),
        pytest.raises(RuntimeError, match="Another operation"),
        lab.operation_lock(),
    ):
        pass
    assert not (state / "operation.lock").exists()


def test_mutated_local_image_rejected(state):
    values = lab.initial_state()
    values["LAB_KAFKA_IMAGE"] = "other:latest"
    lab.write_state(values)
    with pytest.raises(RuntimeError, match="Unexpected local image"):
        lab.read_state()


def test_pinned_prometheus_cannot_drift(state):
    values = lab.initial_state()
    values["LAB_PROMETHEUS_IMAGE"] = "prom/prometheus:latest"
    lab.write_state(values)
    with pytest.raises(RuntimeError, match="Unexpected immutable image"):
        lab.read_state()


def test_rebuild_app_only_builds_api_and_preserves_state(state):
    from types import SimpleNamespace

    values = lab.initial_state()
    calls = []
    docker = SimpleNamespace(policy=lambda v: calls.append(("policy", v["LAB_PROJECT"])),
                             compose=lambda v, *args: calls.append(args))
    lab.perform(SimpleNamespace(command="rebuild-app"), docker)
    assert calls == [("policy", values["LAB_PROJECT"]), ("build", "api")]
    assert lab.read_state() == values


def test_legacy_kafka_state_requires_fresh_checkout(state):
    from types import SimpleNamespace

    values = lab.initial_state()
    assert values.pop("LAB_KAFKA_SERIES") == lab.KAFKA_SERIES
    lab.write_state(values)
    # Read-only diagnostics and stop retain access to legacy state.
    assert lab.read_state() == values
    with pytest.raises(RuntimeError, match="fresh checkout"):
        lab.prepare(None)
    with pytest.raises(RuntimeError, match="fresh checkout"):
        lab.perform(SimpleNamespace(command="up"), SimpleNamespace(policy=lambda _v: None))
    assert lab.read_state() == values
