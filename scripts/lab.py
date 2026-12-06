#!/usr/bin/env python3
"""Safe local launcher, Linux/macOS/Windows. No global package installation."""
import argparse
import base64
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from policy import PORTS, verify

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".lab"
ENVFILE = STATE / "runtime.env"
KAFKA_SERIES = "4.3"
TAGS = {
    "LAB_PROMETHEUS_IMAGE": "prom/prometheus@sha256:ebe85a42acf97bd460779d5a332c26461faedca7a94a6b46d12abfe2ad8f2f63",
}
LOCAL_ROLES = {"LAB_DB_IMAGE": "postgres", "LAB_KAFKA_IMAGE": "kafka",
               "LAB_GRAFANA_IMAGE": "grafana"}
IMAGE_KEYS = ("LAB_APP_IMAGE", *LOCAL_ROLES, *TAGS)
SECRET_KEYS = ("LAB_TOKEN", "LAB_DB_ADMIN_PASSWORD", "LAB_API_DB_PASSWORD", "LAB_AUDIT_DB_PASSWORD",
               "LAB_ANALYTICS_DB_PASSWORD", "LAB_GRAFANA_PASSWORD")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def safe_state(create=False):
    if STATE.is_symlink() or ENVFILE.is_symlink():
        raise RuntimeError("Refusing symlinked lab state")
    if not STATE.exists() and create:
        STATE.mkdir(mode=0o700, exist_ok=True)
    if not STATE.is_dir():
        raise RuntimeError("No lab state; run prepare or start")
    if os.name == "posix":
        if STATE.stat().st_uid != os.getuid():
            raise RuntimeError("Lab state must belong to the current user")
        if stat.S_IMODE(STATE.stat().st_mode) & 0o077:
            raise RuntimeError("Lab state permissions must be 0700")
    if ENVFILE.exists():
        if not ENVFILE.is_file():
            raise RuntimeError("Invalid lab state file")
        if os.name == "posix" and (ENVFILE.stat().st_uid != os.getuid() or stat.S_IMODE(ENVFILE.stat().st_mode) & 0o077):
            raise RuntimeError("Lab credentials must belong to current user and be 0600")


@contextmanager
def operation_lock():
    safe_state(create=True)
    lock = STATE / "operation.lock"
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise RuntimeError("Another operation or interrupted lock exists; inspect .lab/operation.lock before retrying") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()) + "\n")
        yield
    finally:
        lock.unlink()


def read_state():
    safe_state()
    values = dict(line.split("=", 1) for line in ENVFILE.read_text().splitlines() if line)
    if not re.fullmatch(r"eventlab-[a-f0-9]{12}", values.get("LAB_PROJECT", "")):
        raise RuntimeError("Invalid lab project identity")
    for key in SECRET_KEYS:
        if not re.fullmatch(r"[0-9a-f]{64}", values.get(key, "")):
            raise RuntimeError("Invalid generated credential state")
    if not re.fullmatch(r"[A-Za-z0-9_-]{22}", values.get("LAB_CLUSTER_ID", "")):
        raise RuntimeError("Invalid cluster identity")
    for key, role in LOCAL_ROLES.items():
        if values.get(key) != values["LAB_PROJECT"] + "-" + role + ":local":
            raise RuntimeError("Unexpected local image identity; use a fresh reviewed checkout")
    for key, ref in TAGS.items():
        if key in values and values[key] != ref:
            raise RuntimeError("Unexpected immutable image lock")
    app = values.get("LAB_APP_IMAGE", "")
    if app != values["LAB_PROJECT"] + "-app:local":
        repository = os.environ.get("GITHUB_REPOSITORY", "").lower()
        if os.environ.get("GITHUB_ACTIONS") != "true" or not repository or not re.fullmatch(
            re.escape("ghcr.io/" + repository + "@") + r"sha256:[0-9a-f]{64}", app
        ):
            raise RuntimeError("Unexpected application image")
    return values


def write_state(values):
    safe_state(create=True)
    # Atomic replacement; no secret material is printed.
    temp = STATE / ("runtime-" + secrets.token_hex(8) + ".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        for key, value in sorted(values.items()):
            if not re.fullmatch(r"LAB_[A-Z_]+", key) or "\n" in value or "\r" in value:
                raise RuntimeError("Invalid state entry")
            f.write(f"{key}={value}\n")
    os.replace(temp, ENVFILE)


def initial_state():
    safe_state(create=True)
    if ENVFILE.exists():
        return read_state()
    values = {key: secrets.token_hex(32) for key in SECRET_KEYS}
    values["LAB_PROJECT"] = "eventlab-" + secrets.token_hex(6)
    values["LAB_CLUSTER_ID"] = base64.urlsafe_b64encode(secrets.token_bytes(16)).decode().rstrip("=")
    values["LAB_KAFKA_SERIES"] = KAFKA_SERIES
    values["LAB_APP_IMAGE"] = values["LAB_PROJECT"] + "-app:local"
    for key, role in LOCAL_ROLES.items():
        values[key] = values["LAB_PROJECT"] + "-" + role + ":local"
    values["LAB_GIT_SHA"] = os.environ.get("GITHUB_SHA", "local") if os.environ.get("GITHUB_ACTIONS") == "true" else "local"
    write_state(values)
    return values


class Docker:
    def __init__(self, linux_sudo=False):
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("LAB_", "COMPOSE_"))}
        if linux_sudo:
            if not sys.platform.startswith("linux"):
                raise RuntimeError("--linux-sudo is Linux-only")
            self.env.pop("DOCKER_CONTEXT", None)
            self.env.pop("DOCKER_HOST", None)
            self.prefix = ["sudo", "-n", "docker", "--host", "unix:///var/run/docker.sock"]
        else:
            self.prefix = ["docker"]
            host = self.env.get("DOCKER_HOST")
            if host and not host.startswith(("unix://", "npipe://")):
                raise RuntimeError("Refusing remote Docker host")
            context = self.run("context", "show", capture=True).strip()
            endpoint = self.run("context", "inspect", context, "--format", "{{.Endpoints.docker.Host}}", capture=True).strip()
            if not endpoint.startswith(("unix://", "npipe://")):
                raise RuntimeError("Use a trusted local Docker context, not a remote engine")
        self.run("info", "--format", "{{.ServerVersion}}", capture=True)
        self.run("compose", "version", capture=True)

    def run(self, *args, capture=False, check=True):
        completed = subprocess.run([*self.prefix, *args], cwd=ROOT, env=self.env, check=check,
                                   text=True, stdout=subprocess.PIPE if capture else None,
                                   stderr=subprocess.PIPE if capture else None, timeout=1800)
        return completed.stdout if capture else completed.returncode

    def compose(self, values, *args, capture=False, check=True):
        return self.run("compose", "--project-directory", str(ROOT), "--env-file", str(ENVFILE),
                        "-f", str(ROOT / "compose.yaml"), "-p", values["LAB_PROJECT"],
                        *args, capture=capture, check=check)

    def policy(self, values):
        # The resolved config contains generated secrets; only parse in memory.
        verify(json.loads(self.compose(values, "config", "--format", "json", capture=True)), values["LAB_PROJECT"])
        project = values["LAB_PROJECT"]
        ids = self.run("ps", "-aq", "--filter", "label=com.docker.compose.project=" + project, capture=True).split()
        for cid in ids:
            if not re.fullmatch(r"[0-9a-f]{12,64}", cid):
                raise RuntimeError("Unexpected container identity")
            directory = self.run("inspect", "--format", '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}',
                                 cid, capture=True).strip()
            if Path(directory).resolve() != ROOT:
                raise RuntimeError("Existing project belongs to another checkout; no containers changed")
        print("PASS: resolved Compose policy and project ownership", file=sys.stderr)

    def check_ports(self, values):
        # Docker's publish filter can refer to the container port, not the
        # published host port. Inspect actual mappings without printing metadata.
        host_ports = {}
        for cid in self.run("ps", "-q", capture=True).split():
            mappings = json.loads(self.run("inspect", "--format", "{{json .NetworkSettings.Ports}}", cid, capture=True)) or {}
            for bindings in mappings.values():
                for binding in bindings or ():
                    host_ports.setdefault(int(binding["HostPort"]), set()).add(cid)
        for service, (port, _) in PORTS.items():
            owners = host_ports.get(port, set())
            ours = self.compose(values, "ps", "-q", service, capture=True).split()
            if owners:
                if not ours or any(not any(a.startswith(b) or b.startswith(a) for b in ours) for a in owners):
                    raise RuntimeError(f"Port {port} belongs to another Docker service; nothing stopped")
                continue
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError:
                    raise RuntimeError(f"Port {port} is occupied; nothing stopped") from None

    def pull_exact(self, image):
        self.run("pull", image)
        raw = self.run("image", "inspect", image, "--format", "{{json .RepoDigests}}", capture=True)
        repo = image.split("@")[0].split(":")[0].removeprefix("docker.io/")
        matches = [ref for ref in json.loads(raw) if ref.split("@")[0].removeprefix("docker.io/") == repo
                   and DIGEST.fullmatch(ref.split("@")[-1])]
        if "@" in image:
            if not any(ref.split("@")[-1] == image.split("@")[-1] for ref in matches):
                raise RuntimeError("Pulled digest does not match requested immutable image")
            return image
        if len(set(matches)) != 1:
            raise RuntimeError("Could not identify a unique registry digest")
        return image + "@" + matches[0].split("@")[-1]


def require_kafka_series(values):
    # Old state may own Kafka 4.4 data. Keep stop/status available, but never
    # build or start the new 4.3 runtime against those existing volumes.
    if values.get("LAB_KAFKA_SERIES") != KAFKA_SERIES:
        raise RuntimeError("Kafka runtime series changed; preserve state and volumes and use a fresh checkout")


def prepare(docker):
    values = initial_state()
    require_kafka_series(values)
    for key, tag in TAGS.items():
        ref = values.get(key)
        if ref is None:
            values[key] = docker.pull_exact(tag)
            write_state(values)
        else:
            if ref != tag:
                raise RuntimeError("Unexpected image lock; review lab state")
            try:
                docker.run("image", "inspect", ref, capture=True)
            except subprocess.CalledProcessError:
                docker.pull_exact(ref)
    docker.policy(values)
    return values


def build(docker, candidate=None):
    values = prepare(docker)
    if candidate:
        repository = os.environ.get("GITHUB_REPOSITORY", "").lower()
        if os.environ.get("GITHUB_ACTIONS") != "true" or not repository or not re.fullmatch(
            re.escape("ghcr.io/" + repository + "@") + r"sha256:[0-9a-f]{64}", candidate
        ):
            raise RuntimeError("Candidate mode accepts only this repository's verified CI digest")
        docker.pull_exact(candidate)
        values["LAB_APP_IMAGE"] = candidate
    else:
        values["LAB_APP_IMAGE"] = values["LAB_PROJECT"] + "-app:local"
    write_state(values)
    docker.policy(values)
    docker.compose(values, "build", *(["db", "kafka", "grafana"] if candidate else ["api", "db", "kafka", "grafana"]))
    return values


def wait_http(url, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=10) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError("Service did not become ready; run lab.py status / logs")


def wait_workers(token, timeout=150):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            request = urllib.request.Request("http://127.0.0.1:18004/api/state",
                                             headers={"Authorization": "Bearer " + token})
            with opener.open(request, timeout=25) as response:
                snapshot = json.load(response)
            if snapshot["broker"]["available"] and all(
                    any(w["consumer"] == name and w["online"] for w in snapshot["workers"])
                    for name in ("audit", "analytics")):
                print("PASS: both consumer heartbeats online; broker reachable")
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(2)
    raise RuntimeError("Consumers did not become ready; inspect audit and analytics logs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["doctor", "prepare", "build", "rebuild-app", "start", "up", "status", "logs", "stop", "token", "grafana-password", "images", "pause-container", "resume-container", "emit-direct"])
    parser.add_argument("service", nargs="?", choices=["api", "audit", "analytics", "kafka", "db", "topics", "prometheus", "grafana"])
    parser.add_argument("--linux-sudo", action="store_true")
    parser.add_argument("--candidate", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command in {"token", "grafana-password"}:
        print(read_state()["LAB_TOKEN" if args.command == "token" else "LAB_GRAFANA_PASSWORD"])
        return
    docker = Docker(args.linux_sudo)
    if args.command == "doctor":
        print("PASS: local Docker and Compose v2; no containers started")
        print("Recommended: 4 CPU cores, 6+ GB RAM available to Docker, 12 GB free disk")
        return
    if args.command in {"prepare", "build", "rebuild-app", "start", "up", "stop", "pause-container", "resume-container", "emit-direct"}:
        with operation_lock():
            perform(args, docker)
    else:
        perform(args, docker)


def perform(args, docker):
    if args.command in {"prepare", "build", "start"}:
        values = prepare(docker) if args.command == "prepare" else build(docker, args.candidate)
    else:
        values = read_state()
        docker.policy(values)
    if args.command in {"start", "up", "rebuild-app"}:
        require_kafka_series(values)
    if args.command in {"start", "up"}:
        if args.command == "start" and os.environ.get("GITHUB_ACTIONS") != "true":
            print("Local source build: consult current CI security results; not a verified production image.")
        docker.check_ports(values)
        docker.compose(values, "run", "--rm", "--no-deps", "--entrypoint", "/bin/promtool", "prometheus",
                       "check", "config", "/etc/prometheus/prometheus.yml")
        docker.compose(values, "up", "-d", "--no-build", "--pull", "never")
        wait_http("http://127.0.0.1:18004/readyz")
        wait_http("http://127.0.0.1:13004/api/health")
        wait_http("http://127.0.0.1:19004/-/ready")
        wait_workers(values["LAB_TOKEN"])
        print("READY: Studio http://127.0.0.1:18004 | Grafana http://127.0.0.1:13004 | Prometheus http://127.0.0.1:19004")
        print("Run lab.py token for the Studio; lab.py grafana-password for Grafana admin.")
    elif args.command == "rebuild-app":
        if values["LAB_APP_IMAGE"] != values["LAB_PROJECT"] + "-app:local":
            raise RuntimeError("Application rebuild requires the local source image")
        docker.compose(values, "build", "api")
        print("PASS: application rebuilt; run up to apply it without deleting volumes")
    elif args.command == "emit-direct":
        docker.compose(values, "run", "--rm", "--no-deps", "-T", "topics", "python", "-m", "eventlab.direct")
    elif args.command == "status":
        docker.compose(values, "ps", "-a")
    elif args.command == "logs":
        docker.compose(values, "logs", "--tail", "80", *([args.service] if args.service else []))
    elif args.command == "stop":
        docker.compose(values, "down", "--timeout", "30")
        print("Stopped this lab; named volumes preserved.")
    elif args.command == "images":
        for key in IMAGE_KEYS:
            image_id = docker.run("image", "inspect", values[key], "--format", "{{.Id}}", capture=True).strip()
            if not DIGEST.fullmatch(image_id):
                raise RuntimeError("Invalid local image ID")
            print(image_id)
    elif args.command in {"pause-container", "resume-container"}:
        if args.service not in {"audit", "analytics"}:
            raise RuntimeError("Only dedicated consumer containers may be stopped or restarted")
        docker.compose(values, "stop" if args.command == "pause-container" else "start", args.service)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        # Do not print subprocess output/config that may contain credentials.
        print(f"FAIL: {str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__}", file=sys.stderr)
        raise SystemExit(1) from None
