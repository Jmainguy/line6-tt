#!/usr/bin/env bash
set -euo pipefail

repo_dir=$(cd "$(dirname "$0")/.." && pwd)
cd "$repo_dir"
python3 tools/build_phase2_candidate.py \
  --build-script tools/build_phase3_monitor.sh \
  --build-dir evidence/derived/firmware/phase3/monitor-build \
  --output-dir evidence/derived/firmware/phase3/candidate \
  --artifact-name ToneMatchDesktop_v2_61_00_phase3-readonly-monitor.tmf \
  --warning "PHASE 3 READ-ONLY MONITOR CANDIDATE; INSTALL ONLY AFTER PHASE 3 GATE"
