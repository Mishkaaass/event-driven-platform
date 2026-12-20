#!/usr/bin/env python3
"""Evidence-scoped review of two known Go pseudo-version false detections.

Not a generic ignore mechanism. All other images use the original scanner.
The exact rebuilt filesystem and Grafana binary are checked before review.
Raw Trivy reports remain intact. Any other blocking finding fails closed.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

UPSTREAM = "e63407660e05599dab9b5226842a47d8ce9af7f0"
TEMPO = "525d1bab07e0257b7b9dc73189eaa6b9d32059e8"
MODULE = "github.com/grafana/tempo"
VERSION = "v1.5.1-0.20260427112133-525d1bab07e0"
SUM = "h1:kE5kdMnyPJmlNUdWhahfzqPYB3vM8DtAxgWymbB8nOA="
TARGET = "usr/share/grafana/bin/grafana"
FIXES = {
    "CVE-2026-21728": "650eb1985a0776789c8564122990f588a742356f",
    "CVE-2026-28377": "bb8ca663db34a0980c9758b40d918fda3b4dbec3",
}
BLOBS = {
    "modules/frontend/config.go": ("c3ed2c4e957157c892dcb1d0f57c32ec98c72659", "MaxLimit:               256 * 1024,"),
    "modules/frontend/config_test.go": ("cc17937f4ea22d1c8df7ab67e081be7215da770b", "assert.Equal(t, uint32(256*1024), cfg.Search.Sharder.MaxLimit)"),
    "tempodb/backend/s3/config.go": ("90947d34f73ae7ebeafdf59f60629b71b61220e4", 'CustomerEncryptionKey flagext.Secret \x60yaml:"encryption_key"\x60'),
    "tempodb/backend/s3/config_test.go": ("b4ce7a3192663836c9ecfa8fc2abb9a230539381", "func TestSSEConfigEncryptionKeyRedacted"),
    "tempodb/backend/s3/s3.go": ("2e6c56277dc6ad93bfa12d53f098851feef738a8", "key := cfg.SSE.CustomerEncryptionKey.String()"),
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def api(path):
    return json.loads(run("gh", "api", path))


def prove():
    """Verify upstream fixes are ancestors and the exact source retains them."""
    for cve, commit in FIXES.items():
        data = api(f"repos/grafana/tempo/compare/{commit}...{TEMPO}")
        require(data["status"] == "ahead" and data["behind_by"] == 0,
                f"{cve}: fix ancestry changed")
        require(data["merge_base_commit"]["sha"] == commit, f"{cve}: incorrect merge base")
        print(f"Verified upstream ancestry: {cve} {commit} -> {TEMPO}")
    for path, (expected, marker) in BLOBS.items():
        obj = api(f"repos/grafana/tempo/contents/{path}?ref={TEMPO}")
        raw = base64.b64decode(obj["content"], validate=False)
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        require(blob == expected == obj["sha"] and marker in raw.decode(),
                f"Source proof differs: {path}")
        print(f"Verified fixed source blob: {path} {blob}")
    source = api(f"repos/grafana/grafana/contents/go.sum?ref={UPSTREAM}")
    lines = base64.b64decode(source["content"]).decode().splitlines()
    require(f"{MODULE} {VERSION} {SUM}" in lines, "Grafana source module checksum differs")


def inspect(image):
    data = json.loads(run("docker", "image", "inspect", image))
    require(len(data) == 1, "Ambiguous image")
    return data[0]


def binary_digest(image):
    with tempfile.TemporaryDirectory() as folder:
        cid = run("docker", "create", image)
        try:
            dest = Path(folder) / "grafana"
            subprocess.run(["docker", "cp", f"{cid}:/{TARGET}", str(dest)], check=True)
            with dest.open("rb") as handle:
                return hashlib.file_digest(handle, "sha256").hexdigest()
        finally:
            subprocess.run(["docker", "container", "rm", cid], check=True, stdout=subprocess.DEVNULL)


def check_identity(data):
    require(data["Architecture"] == "amd64" and data["Os"] == "linux",
            "Unreviewed platform")
    require(data["Config"]["Labels"]["org.opencontainers.image.revision"] == UPSTREAM,
            "Unexpected upstream revision")
    layers = data["RootFS"]["Layers"]
    require(bool(layers) and all(re.fullmatch(r"sha256:[a-f0-9]{64}", x) for x in layers),
            "Missing filesystem identity")
    return layers


def record(image, build_info, output):
    lines = Path(build_info).read_text().splitlines()
    matches = [i for i, line in enumerate(lines) if line.split()[:2] == ["dep", MODULE]]
    require(len(matches) == 1, "Expected exact Tempo module in Go build info")
    idx = matches[0]
    require(lines[idx].split() == ["dep", MODULE, VERSION, SUM], "Module version/checksum differs")
    require(idx + 1 == len(lines) or not lines[idx + 1].lstrip().startswith("=>"),
            "Unreviewed Go module replacement")
    require("go1.26.12" in lines[0], "Unexpected compiler")
    data = inspect(image)
    lock = {
        "schema": 1, "source": UPSTREAM, "tempo_commit": TEMPO,
        "tempo_version": VERSION, "tempo_sum": SUM, "fixes": FIXES,
        "image_id": data["Id"], "layers": check_identity(data),
        "binary_sha256": binary_digest(image),
    }
    Path(output).write_text(json.dumps(lock, sort_keys=True, indent=2) + "\n")
    print(json.dumps(lock, sort_keys=True))


def reviewed(result, vulnerability):
    return (
        result.get("Target", "").lstrip("/") == TARGET
        and result.get("Type") == "gobinary"
        and vulnerability.get("PkgName") == MODULE
        and vulnerability.get("InstalledVersion") == VERSION
        and vulnerability.get("Severity") == "HIGH"
        and vulnerability.get("VulnerabilityID") in FIXES
    )


def scan(image, lock_path, reports):
    lock = json.loads(Path(lock_path).read_text())
    require(lock.get("schema") == 1 and lock.get("source") == UPSTREAM
            and lock.get("tempo_commit") == TEMPO and lock.get("tempo_version") == VERSION
            and lock.get("tempo_sum") == SUM and lock.get("fixes") == FIXES
            and re.fullmatch(r"[a-f0-9]{64}", lock.get("binary_sha256", "")),
            "Invalid review lock")
    data = inspect(image)
    # Only the exact same filesystem is eligible. A Dockerfile USER-only
    # derivative may have a different config ID without changing its files.
    if data.get("RootFS", {}).get("Layers") != lock["layers"]:
        return 3
    require(check_identity(data) == lock["layers"], "Image identity differs")
    require(binary_digest(image) == lock["binary_sha256"], "Grafana binary differs")
    output = Path(reports)
    output.mkdir(parents=True, exist_ok=True)
    blocked = []
    for name, severity, unfixed in (
        ("raw", "HIGH,CRITICAL", "false"),
        ("critical", "CRITICAL", "false"),
        ("fixable-high", "HIGH", "true"),
    ):
        dest = output / f'{data["Id"].split(":")[1]}-{name}.json'
        subprocess.run(
            ["trivy", "image", "--image-src", "docker", "--scanners", "vuln",
             "--pkg-types", "os,library", "--no-progress", "--ignorefile", "/dev/null",
             "--severity", severity, "--ignore-unfixed=" + unfixed, "--exit-code", "0",
             "--format", "json", "--output", str(dest), data["Id"]],
            check=True,
        )
        report = json.loads(dest.read_text())
        results = report.get("Results")
        require(isinstance(results, list) and any(
            r.get("Target", "").lstrip("/") == TARGET and r.get("Type") == "gobinary"
            for r in results
        ), "Raw report is missing the Grafana Go binary")
        actual = report.get("Metadata", {}).get("ImageID")
        require(actual == data["Id"], "Report image identity differs")
        for result in results:
            for v in result.get("Vulnerabilities") or []:
                is_reviewed = reviewed(result, v)
                state = "VERIFIED FIXED (pseudo-version)" if is_reviewed else "RAW FINDING"
                print(name, state, result.get("Target"), v.get("PkgName"),
                      v.get("InstalledVersion"), v.get("VulnerabilityID"), v.get("Severity"),
                      flush=True)
                if name != "raw" and not is_reviewed:
                    blocked.append((result.get("Target"), v.get("VulnerabilityID")))
    require(not blocked, f"Unresolved blocking findings: {blocked}")
    print("PASS: exact Grafana filesystem; two evidence-scoped fixed-status findings only")
    return 0


def selftest():
    result = {"Target": TARGET, "Type": "gobinary"}
    v = {"PkgName": MODULE, "InstalledVersion": VERSION,
         "Severity": "HIGH", "VulnerabilityID": "CVE-2026-21728"}
    require(reviewed(result, v), "Expected finding did not match")
    require(reviewed(result, dict(v, VulnerabilityID="CVE-2026-28377")), "Second fix missing")
    for update in ({"Severity": "CRITICAL"}, {"PkgName": "other"},
                   {"InstalledVersion": "other"}, {"VulnerabilityID": "CVE-2026-99999"}):
        require(not reviewed(result, dict(v, **update)), "Overbroad vulnerability review")
    require(not reviewed(dict(result, Target="other/bin/grafana"), v), "Overbroad target")
    require(not reviewed(dict(result, Type="node-pkg"), v), "Overbroad type")
    print("PASS: review classifier positive and negative cases")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prove")
    sub.add_parser("selftest")
    rec = sub.add_parser("record")
    rec.add_argument("image")
    rec.add_argument("build_info")
    rec.add_argument("output")
    check = sub.add_parser("scan")
    check.add_argument("image")
    check.add_argument("lock")
    check.add_argument("reports")
    args = parser.parse_args()
    if args.command == "prove":
        prove()
    elif args.command == "selftest":
        selftest()
    elif args.command == "record":
        record(args.image, args.build_info, args.output)
    else:
        return scan(args.image, args.lock, args.reports)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
