#!/usr/bin/env python3
"""Apply the frozen Phase 9 per-output acceptance thresholds."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--full-range", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite {args.output}")
    measurement = json.loads(args.measurement.read_text())
    session = json.loads(args.session.read_text())
    if measurement.get("schema") != "line6-tt-phase9-roundtrip-measurement-v1" or \
       session.get("schema") != "line6-tt-phase9-roundtrip-v1":
        raise ValueError("wrong Phase 9 report schema")
    session_hash = hashlib.sha256(args.session.read_bytes()).hexdigest()
    if measurement.get("session_sha256") != session_hash or \
       measurement.get("capture_sha256") != session.get("capture_sha256"):
        raise ValueError("measurement/session hash chain is broken")
    final = session["final_status"]
    physical = measurement["channels"][3]["measurement"]
    checks = {
        "capture_geometry": session["audio"] == {
            "rate": 48000, "channels": 4, "sample_width": 4, "frames": 576000},
        "playback_and_capture_exit": session["pw_record_returncode"] in (0, 1),
        "rollback": final["phase"] == 6 and final["disabled_mask"] == 0x3ff and
                    final["restored_mask"] == 0x3ff and final["first_error"] == 0 and
                    final["final_model"] == final["original_model"],
        "signal_present": physical["tone_rms_dbfs"] > -80,
        "not_clipped": physical["peak_dbfs"] < -1,
        "latency_at_most_40_ms":
            measurement["latency"]["guitar_input_to_physical_output_ms"] <= 40,
    }
    if args.full_range:
        checks["response_at_most_1_db_peak_to_peak"] = \
            measurement["physical_output_vs_usb"]["peak_to_peak_db"] <= 1
    result = {
        "schema": "line6-tt-phase9-output-acceptance-v1",
        "physical_output": session["physical_output"],
        "measurement_sha256": hashlib.sha256(args.measurement.read_bytes()).hexdigest(),
        "session_sha256": session_hash,
        "full_range_required": args.full_range,
        "checks": checks,
        "accepted": all(checks.values()),
        "thresholds": {"minimum_tone_rms_dbfs": -80, "maximum_peak_dbfs": -1,
                       "maximum_latency_ms": 40,
                       "maximum_response_peak_to_peak_db": 1 if args.full_range else None},
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"output={args.output} accepted={str(result['accepted']).lower()}")
    if not result["accepted"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
