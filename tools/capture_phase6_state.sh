#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "usage: $0 LABEL OUTPUT" >&2
  exit 2
fi

label=$1
output=$2
repo_dir=$(cd "$(dirname "$0")/.." && pwd)
client="$repo_dir/target/release/line6-tt"

if [[ ! -x "$client" ]]; then
  echo "release client is missing: $client" >&2
  exit 1
fi
if [[ -e "$output" ]]; then
  echo "refusing to overwrite evidence: $output" >&2
  exit 1
fi
mkdir -p "$(dirname "$output")"

{
  echo "format=line6-tt-phase6-state-v1"
  echo "label=$label"
  echo "started=$(date --iso-8601=ns)"
  echo "section=usb_identity"
  lsusb -d 0e41:5064
  echo "section=firmware_version"
  "$client" version
  echo "section=bridge_status_before"
  "$client" bridge-status
  echo "section=runtime_owner"
  "$client" companion-signature
  echo "section=audio_clock"
  "$client" audio-clock-snapshot
  echo "section=i2s0"
  "$client" i2s0-snapshot
  echo "section=usb0"
  "$client" usb0-snapshot
  echo "section=gpdma"
  "$client" gpdma-snapshot
  echo "section=bridge_status_after"
  "$client" bridge-status
  echo "section=metadata"
  echo "finished=$(date --iso-8601=ns)"
} >"$output"

sha256sum "$output"
