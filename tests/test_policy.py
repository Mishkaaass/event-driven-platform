import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from policy import NETWORKS, PORTS, verify  # noqa: E402


def good_config():
    services = {}
    for name, nets in NETWORKS.items():
        s = {"networks": {n: {} for n in nets}, "security_opt": ["no-new-privileges:true"], "pull_policy": "never"}
        if name in PORTS:
            s["ports"] = [{"host_ip": "127.0.0.1", "published": str(PORTS[name][0]), "target": PORTS[name][1]}]
        if name in {"api", "audit", "analytics", "topics"}:
            s.update(user="10001:10001", read_only=True, cap_drop=["ALL"],
                     image="eventlab-123456abcdef-app:local",
                     tmpfs=["/tmp:size=32m,mode=1777"])
        if name == "prometheus":
            s["image"] = "prom/prometheus@sha256:ebe85a42acf97bd460779d5a332c26461faedca7a94a6b46d12abfe2ad8f2f63"
        if name in {"kafka", "db", "grafana"}:
            s["image"] = "eventlab-123456abcdef-" + ("postgres" if name == "db" else name) + ":local"
        if name == "kafka":
            s["user"] = "1000:1000"
        if name == "grafana":
            s.update(user="472:0", read_only=True, cap_drop=["ALL"],
                     tmpfs=["/tmp:rw,noexec,nosuid,nodev,size=64m"])
        services[name] = s
    project = "eventlab-123456abcdef"
    return {"name": project, "services": services, "networks": {n: {"internal": n != "edge", "name": project + "_" + n} for n in ("edge", "events", "storage", "monitoring")},
            "volumes": {n: {"name": project + "_" + n} for n in ("kafka_data", "db_data", "prom_data", "grafana_data")}}


def test_safe_resolved_contract():
    verify(good_config())


@pytest.mark.parametrize("change", [
    lambda c: c["services"]["api"]["ports"][0].update(host_ip="0.0.0.0"),
    lambda c: c["services"]["kafka"].update(ports=[{"published": 9092}]),
    lambda c: c["services"]["analytics"].update(privileged=True),
    lambda c: c["services"]["audit"].update(user="0:0"),
    lambda c: c["services"]["audit"].update(volumes=[{"type": "bind", "source": "/var/run/docker.sock", "target": "/var/run/docker.sock"}]),
    lambda c: c["services"]["kafka"].update(image="apache/kafka:latest"),
    lambda c: c["services"]["audit"].update(image="unrelated:latest"),
    lambda c: c["services"]["grafana"].update(read_only=False),
    lambda c: c["services"]["grafana"].update(tmpfs=["/tmp:rw", "noexec", "nosuid", "nodev", "size=64m"]),
    lambda c: c["services"]["api"].update(tmpfs=["/tmp:size=32m", "mode=1777"]),
    lambda c: c["services"]["audit"].update(tmpfs=["/etc:size=32m,mode=1777"]),
    lambda c: c["services"]["grafana"].update(tmpfs=["/tmp:rw,size=64m"]),
    lambda c: c["services"]["kafka"].update(tmpfs=["/tmp:size=32m"]),
    lambda c: c["services"]["audit"].update(volumes=[{"type":"volume","source":"db_data","target":"/data"}]),
    lambda c: c["networks"]["storage"].update(internal=False),
    lambda c: c["volumes"]["db_data"].update(external=True),
    lambda c: c["volumes"]["db_data"].update(name="other-db"),
    lambda c: c["networks"]["events"].update(name="unrelated-network"),
])
def test_policy_fails_closed(change):
    config = copy.deepcopy(good_config())
    change(config)
    with pytest.raises(ValueError):
        verify(config)
