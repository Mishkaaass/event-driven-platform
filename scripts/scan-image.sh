#!/bin/sh
# Match the portfolio release policy: all critical and fixable high findings block.
set -eu
[ "$#" -eq 1 ] && [ -n "$1" ] || exit 2
image="$1"
# A locally present image may qualify only by exact reviewed filesystem and
# binary identity. Any other image follows the original strict scan path.
if docker image inspect "$image" >/dev/null 2>&1; then
    here="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
    if python3 "$here/review-grafana-scan.py" "$image" "${RUNNER_TEMP:-/tmp}/grafana-raw-scans"; then
        exit 0
    else
        rc=$?
        [ "$rc" -eq 3 ] || exit "$rc"
    fi
fi
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity HIGH,CRITICAL --ignore-unfixed=false --exit-code 0 "$image"
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity CRITICAL --ignore-unfixed=false --exit-code 1 "$image"
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity HIGH --ignore-unfixed=true --exit-code 1 "$image"
