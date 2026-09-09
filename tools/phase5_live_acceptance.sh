#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
output_dir=${1:-"$repo_dir/evidence/derived/firmware/phase5"}
mkdir -p "$output_dir"
cd "$repo_dir"

binary="$repo_dir/target/release/line6-tt"
test -x "$binary"

{
  date --iso-8601=seconds
  "$binary" info
  "$binary" version
  "$binary" monitor-info --transcript "$output_dir/monitor-info-transcript.txt"
  "$binary" monitor-health --transcript "$output_dir/monitor-health-transcript.txt"
  "$binary" monitor-reset --transcript "$output_dir/monitor-reset-transcript.txt"
  "$binary" audio-info
} > "$output_dir/normal-acceptance.txt" 2>&1

"$binary" monitor-snapshot "$output_dir/baseline.tts1" \
  --transcript "$output_dir/baseline-transcript.txt" \
  > "$output_dir/baseline-result.txt" 2>&1
sha256sum "$output_dir/baseline.tts1" > "$output_dir/baseline-file-sha256.txt"

for iteration in 1 2 3; do
  "$binary" monitor-info --transcript "$output_dir/repeat-$iteration-transcript.txt" \
    > "$output_dir/repeat-$iteration.txt" 2>&1
done

echo "phase5_normal_acceptance=passed output=$output_dir"
