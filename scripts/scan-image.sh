#!/bin/sh
# Match the portfolio release policy: all critical and fixable high findings block.
set -eu
[ "$#" -eq 1 ] && [ -n "$1" ] || exit 2
image="$1"
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity HIGH,CRITICAL --ignore-unfixed=false --exit-code 0 "$image"
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity CRITICAL --ignore-unfixed=false --exit-code 1 "$image"
trivy image --image-src docker --scanners vuln --pkg-types os,library --no-progress --severity HIGH --ignore-unfixed=true --exit-code 1 "$image"
