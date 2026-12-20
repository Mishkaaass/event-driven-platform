#!/usr/bin/env python3
"""Review two fixed Tempo findings only on the verified Grafana filesystem."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "grafana-review-lock.json"
TARGET = "usr/share/grafana/bin/grafana"
MODULE = "github.com/grafana/tempo"
VERSION = "v1.5.1-0.20260427112133-525d1bab07e0"
UPSTREAM = "e63407660e05599dab9b5226842a47d8ce9af7f0"
FIXES = {
    "CVE-2026-21728": "650eb1985a0776789c8564122990f588a742356f",
    "CVE-2026-28377": "bb8ca663db34a0980c9758b40d918fda3b4dbec3",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def binary_digest(image):
    with tempfile.TemporaryDirectory() as folder:
        cid = run("docker", "create", image)
        try:
            dest = Path(folder) / "grafana"
            subprocess.run(["docker", "cp", f"{cid}:/{TARGET}", str(dest)], check=True)
            with dest.open("rb") as handle:
                return hashlib.file_digest(handle, "sha256").hexdigest()
        finally:
            subprocess.run(
                ["docker", "container", "rm", cid],
                check=True,
                stdout=subprocess.DEVNULL,
            )


def reviewed(result, finding):
    return (
        result.get("Target", "").lstrip("/") == TARGET
        and result.get("Type") == "gobinary"
        and finding.get("PkgName") == MODULE
        and finding.get("InstalledVersion") == VERSION
        and finding.get("Severity") == "HIGH"
        and finding.get("VulnerabilityID") in FIXES
    )


def selftest():
    result = {"Target": TARGET, "Type": "gobinary"}
    finding = {
        "PkgName": MODULE,
        "InstalledVersion": VERSION,
        "Severity": "HIGH",
        "VulnerabilityID": "CVE-2026-21728",
    }
    require(reviewed(result, finding), "Expected exact finding")
    require(
        reviewed(result, dict(finding, VulnerabilityID="CVE-2026-28377")),
        "Expected second finding",
    )
    for change in (
        {"Severity": "CRITICAL"},
        {"PkgName": "other"},
        {"InstalledVersion": "other"},
        {"VulnerabilityID": "CVE-2026-99999"},
    ):
        require(not reviewed(result, dict(finding, **change)), "Overbroad review")
    require(
        not reviewed(dict(result, Target="other/bin/grafana"), finding),
        "Overbroad target",
    )
    require(
        not reviewed(dict(result, Type="node-pkg"), finding),
        "Overbroad type",
    )
    print("PASS: evidence review positive and negative cases")


def scan(image, reports):
    lock = json.loads(LOCK.read_text())
    require(
        lock["schema"] == 1
        and lock["source"] == UPSTREAM
        and lock["tempo_version"] == VERSION
        and lock["fixes"] == FIXES
        and lock["tempo_commit"] == "525d1bab07e0257b7b9dc73189eaa6b9d32059e8"
        and lock["tempo_sum"] == "h1:kE5kdMnyPJmlNUdWhahfzqPYB3vM8DtAxgWymbB8nOA="
        and re.fullmatch(r"[a-f0-9]{64}", lock["binary_sha256"])
        and bool(lock["layers"]),
        "Invalid reviewed identity",
    )
    data = json.loads(run("docker", "image", "inspect", image))
    require(len(data) == 1, "Ambiguous image")
    data = data[0]
    if data.get("RootFS", {}).get("Layers") != lock["layers"]:
        return 3
    require(
        data["Architecture"] == "amd64"
        and data["Os"] == "linux"
        and data["Config"]["Labels"]["org.opencontainers.image.revision"] == UPSTREAM,
        "Unreviewed platform or source",
    )
    require(binary_digest(image) == lock["binary_sha256"], "Binary differs")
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
            [
                "trivy",
                "image",
                "--image-src",
                "docker",
                "--scanners",
                "vuln",
                "--pkg-types",
                "os,library",
                "--no-progress",
                "--ignorefile",
                "/dev/null",
                "--severity",
                severity,
                "--ignore-unfixed=" + unfixed,
                "--exit-code",
                "0",
                "--format",
                "json",
                "--output",
                str(dest),
                data["Id"],
            ],
            check=True,
        )
        report = json.loads(dest.read_text())
        results = report.get("Results")
        require(
            isinstance(results, list)
            and any(
                r.get("Target", "").lstrip("/") == TARGET
                and r.get("Type") == "gobinary"
                for r in results
            ),
            "Missing Grafana binary report",
        )
        require(
            report.get("Metadata", {}).get("ImageID") == data["Id"],
            "Report image identity differs",
        )
        for result in results:
            for finding in result.get("Vulnerabilities") or []:
                fixed = reviewed(result, finding)
                state = "VERIFIED FIXED (pseudo-version)" if fixed else "RAW FINDING"
                print(
                    name,
                    state,
                    result.get("Target"),
                    finding.get("PkgName"),
                    finding.get("InstalledVersion"),
                    finding.get("VulnerabilityID"),
                    finding.get("Severity"),
                    flush=True,
                )
                if name != "raw" and not fixed:
                    blocked.append(
                        (result.get("Target"), finding.get("VulnerabilityID"))
                    )
    require(not blocked, f"Unresolved blocking findings: {blocked}")
    print("PASS: exact reviewed Grafana filesystem; no unresolved blocking findings")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?")
    parser.add_argument("reports", nargs="?")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        selftest()
        return 0
    if not args.image or not args.reports:
        parser.error("image and reports are required")
    return scan(args.image, args.reports)


if __name__ == "__main__":
    raise SystemExit(main())
