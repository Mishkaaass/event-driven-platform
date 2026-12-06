"""Fail closed on the resolved Compose safety contract (never print resolved secrets)."""
import json
import re
import sys
from pathlib import Path

SERVICES = {"kafka", "db", "topics", "api", "audit", "analytics", "prometheus", "grafana"}
PORTS = {"api": (18004, 8000), "prometheus": (19004, 9090), "grafana": (13004, 3000)}
NETWORKS = {
    "kafka": {"events"}, "db": {"storage"}, "topics": {"events"},
    "audit": {"events", "storage"}, "analytics": {"events", "storage"},
    "api": {"edge", "events", "storage", "monitoring"},
    "prometheus": {"edge", "monitoring"}, "grafana": {"edge", "monitoring"},
}
NAMED_MOUNTS = {
    "kafka": ("kafka_data", "/var/lib/kafka/data"),
    "db": ("db_data", "/var/lib/postgresql"),
    "prometheus": ("prom_data", "/prometheus"),
    "grafana": ("grafana_data", "/var/lib/grafana"),
}
ROOT = Path(__file__).resolve().parents[1]
BIND_SOURCES = {
    (ROOT / "deploy/prometheus/prometheus.yml", "/etc/prometheus/prometheus.yml"),
    (ROOT / "deploy/prometheus/rules.yml", "/etc/prometheus/rules.yml"),
    (ROOT / "deploy/grafana/provisioning", "/etc/grafana/provisioning"),
    (ROOT / "deploy/grafana/dashboards", "/etc/grafana/lab-dashboards"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify(config, expected_project=None):
    project = config.get("name")
    require(isinstance(project, str) and re.fullmatch(r"eventlab-[a-f0-9]{12}", project), "invalid project identity")
    if expected_project is not None:
        require(project == expected_project, "unexpected project identity")
    services = config.get("services", {})
    require(set(services) == SERVICES, "unexpected service set")
    require(set(config.get("networks", {})) == {"edge", "events", "storage", "monitoring"}, "unexpected networks")
    for name, network in config["networks"].items():
        require(not network.get("external") and not network.get("driver_opts"), "external/custom network forbidden")
        require(network.get("name") == project + "_" + name, "network must belong to the dedicated project")
        require(network.get("driver", "bridge") == "bridge", "non-bridge network forbidden")
        if name != "edge":
            require(network.get("internal") is True, "backend network must be internal")
    for name, service in services.items():
        for option in ("privileged", "network_mode", "pid", "ipc", "devices", "cap_add", "volumes_from", "extra_hosts", "container_name", "uts", "use_api_socket"):
            require(not service.get(option), f"{name}: forbidden option {option}")
        require(set(service.get("networks", {})) == NETWORKS[name], f"{name}: unexpected network membership")
        require("no-new-privileges:true" in service.get("security_opt", []), f"{name}: privilege escalation not blocked")
        ports = service.get("ports", [])
        if name in PORTS:
            require(len(ports) == 1, f"{name}: unexpected port count")
            p = ports[0]
            require(p.get("host_ip") == "127.0.0.1" and int(p["published"]) == PORTS[name][0]
                    and int(p["target"]) == PORTS[name][1] and p.get("protocol", "tcp") == "tcp",
                    f"{name}: port not restricted to expected loopback")
        else:
            require(not ports, f"{name}: unexpected published port")
        for volume in service.get("volumes", []):
            if volume.get("type") == "bind":
                require(volume.get("read_only") is True and
                        (Path(volume["source"]).resolve(), volume["target"]) in BIND_SOURCES,
                        f"{name}: unexpected bind mount")
            else:
                require(volume.get("type") == "volume" and
                        (volume.get("source"), volume.get("target")) == NAMED_MOUNTS.get(name),
                        f"{name}: unexpected volume")
        # YAML flow lists split unquoted comma-separated tmpfs options into
        # separate mount targets. Reject malformed mounts before Docker startup.
        expected = {
            "api": {"size=32m", "mode=1777"},
            "audit": {"size=32m", "mode=1777"},
            "analytics": {"size=32m", "mode=1777"},
            "topics": {"size=32m", "mode=1777"},
            "grafana": {"rw", "noexec", "nosuid", "nodev", "size=64m"},
        }.get(name)
        mounts = service.get("tmpfs", [])
        if expected is None:
            require(not mounts, f"{name}: unexpected tmpfs mount")
        else:
            require(isinstance(mounts, list) and len(mounts) == 1
                    and isinstance(mounts[0], str), f"{name}: invalid tmpfs list")
            target, sep, options = mounts[0].partition(":")
            flags = options.split(",")
            require(target == "/tmp" and sep == ":" and len(flags) == len(expected)
                    and set(flags) == expected, f"{name}: invalid tmpfs mount or options")
        require(service.get("pull_policy") == "never", f"{name}: implicit pull forbidden")
        if name == "prometheus":
            require(service.get("image") == "prom/prometheus@sha256:ebe85a42acf97bd460779d5a332c26461faedca7a94a6b46d12abfe2ad8f2f63",
                    "prometheus: exact reviewed image digest required")
        if name in {"kafka", "db", "grafana"}:
            role = "postgres" if name == "db" else name
            require(service.get("image") == project + "-" + role + ":local", f"{name}: unexpected image identity")
        if name == "grafana":
            require(service.get("user") == "472:0" and service.get("read_only") is True
                    and "ALL" in service.get("cap_drop", []), "grafana: isolation contract violated")
        if name == "kafka":
            require(service.get("user") == "1000:1000", "kafka: must run as vendor non-root UID")
        if name in {"api", "audit", "analytics", "topics"}:
            image = service.get("image", "")
            require(image == services["api"].get("image") and
                    (image == project + "-app:local" or
                     re.fullmatch(r"ghcr\.io/mishkaaass/event-driven-platform@sha256:[0-9a-f]{64}", image)),
                    f"{name}: application image mismatch")
            require(service.get("user") == "10001:10001" and service.get("read_only") is True
                    and "ALL" in service.get("cap_drop", []), f"{name}: rootless read-only contract violated")
    require(set(config.get("volumes", {})) == {"kafka_data", "db_data", "prom_data", "grafana_data"}, "unexpected volumes")
    for name, volume in config["volumes"].items():
        require(not volume.get("external") and not volume.get("driver_opts"), "external/custom volumes forbidden")
        require(volume.get("name") == project + "_" + name, "volume must belong to the dedicated project")


if __name__ == "__main__":
    try:
        verify(json.load(sys.stdin))
    except (ValueError, TypeError, KeyError) as exc:
        # Errors created by require contain only a policy description; never echo config.
        print(f"FAIL: Compose policy: {type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
    print("PASS: resolved Compose security contract")
