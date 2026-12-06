#!/usr/bin/env bash
set -Eeuo pipefail
images="$(python scripts/lab.py images)"
test "$(printf '%s\n' "$images" | wc -l)" -eq 5
failed=0
while IFS= read -r image; do
    [[ "$image" =~ ^sha256:[a-f0-9]{64}$ ]]
    echo "Scanning exact runtime: $image"
    if sh scripts/scan-image.sh "$image"; then
        echo "[PASS] $image"
    else
        echo "[FAIL] $image"
        failed=1
    fi
done <<< "$images"
test "$failed" -eq 0
