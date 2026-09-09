#!/usr/bin/env python3
"""Analyze one channel-isolated TT headphone leg through a balanced TRS input."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from phase9_audio_measure import RATE, align_capture, analyze_channel, read_capture, rms


def active_source_channel(source):
    levels = [rms(source[:, channel]) for channel in range(2)]
    active = int(np.argmax(levels))
    inactive = 1 - active
    if levels[active] < 1e-6 or levels[inactive] > levels[active] * 1e-9:
        raise ValueError(f"stimulus must have exactly one active channel: rms={levels}")
    return active, levels


def strongest_capture_channel(capture):
    levels = [rms(capture[:, channel]) for channel in range(2)]
    return int(np.argmax(levels)), levels


def analyze(stimulus_path, capture_path, topology):
    source = read_capture(stimulus_path)
    capture = read_capture(capture_path)
    active, source_levels = active_source_channel(source)
    # align_capture averages source channels, which preserves timing for a
    # one-leg stimulus; magnitude scaling does not affect the lag estimate.
    aligned, alignment = align_capture(capture, source)
    measured, capture_levels = strongest_capture_channel(aligned)
    reference = source[:, active]
    values = aligned[:, measured]
    polarity_dot = float(np.dot(values, reference))
    measurement = analyze_channel(values, reference)
    silence_margin_db = measurement["tone_rms_dbfs"] - measurement["silence_rms_dbfs"]
    uncontaminated = silence_margin_db >= 20.0
    return {
        "schema": "line6-tt-phase9-headphone-leg-v1",
        "sample_rate": RATE,
        "stimulus": str(stimulus_path),
        "stimulus_sha256": hashlib.sha256(stimulus_path.read_bytes()).hexdigest(),
        "capture": str(capture_path),
        "capture_sha256": hashlib.sha256(capture_path.read_bytes()).hexdigest(),
        "topology": topology,
        "stimulus_active_leg": "left" if active == 0 else "right",
        "stimulus_channel_rms": source_levels,
        "capture_selected_channel": measured,
        "capture_channel_rms": capture_levels,
        "balanced_input_polarity": "positive" if polarity_dot >= 0 else "negative",
        "expected_polarity": "positive" if active == 0 else "negative",
        "polarity_matches_trs_wiring": (polarity_dot >= 0) == (active == 0),
        "silence_below_tone_db": silence_margin_db,
        "uncontaminated": uncontaminated,
        "alignment": alignment,
        "measurement": measurement,
        "interpretation": (
            "A balanced TRS input measures headphone tip minus ring. With only one "
            "headphone leg driven, left is positive and right is polarity-inverted."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--topology", required=True)
    args = parser.parse_args()
    if args.report.exists():
        parser.error(f"refusing to overwrite {args.report}")
    report = analyze(args.stimulus, args.capture, args.topology)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(f"report={args.report} leg={report['stimulus_active_leg']} "
          f"polarity={report['balanced_input_polarity']} "
          f"matches={report['polarity_matches_trs_wiring']} "
          f"uncontaminated={report['uncontaminated']}")
    if not report["uncontaminated"]:
        raise SystemExit("capture rejected: silence is less than 20 dB below the test tone")


if __name__ == "__main__":
    main()
