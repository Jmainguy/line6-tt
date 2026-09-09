#!/usr/bin/env python3
"""Analyze a four-channel Phase 9 common-timeline round-trip capture."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from phase9_audio_measure import RATE, align_capture, analyze_channel, read_capture

NAMES = ("octa_output_monitor", "tt_usb_left", "tt_usb_right", "physical_output")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("session", type=Path)
    parser.add_argument("stimulus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite {args.output}")
    session = json.loads(args.session.read_text())
    if session.get("schema") != "line6-tt-phase9-roundtrip-v1":
        raise ValueError("session is not a Phase 9 round-trip report")
    capture_hash = hashlib.sha256(args.capture.read_bytes()).hexdigest()
    stimulus_hash = hashlib.sha256(args.stimulus.read_bytes()).hexdigest()
    if session.get("capture_sha256") != capture_hash or \
       session.get("stimulus_sha256") != stimulus_hash:
        raise ValueError("capture or stimulus SHA-256 does not match the session")
    rate, raw = wavfile.read(args.capture)
    if rate != RATE or raw.ndim != 2 or raw.shape[1] != 4:
        raise ValueError("capture must be four-channel 48-kHz PCM")
    capture = raw.astype(np.float64) / np.iinfo(np.int32).max
    stimulus = read_capture(args.stimulus)
    channels = []
    for index, name in enumerate(NAMES):
        aligned, alignment = align_capture(capture[:, index:index + 1], stimulus)
        channels.append({"name": name, "alignment": alignment,
                         "measurement": analyze_channel(aligned[:, 0], stimulus[:, 0])})
    offsets = [channel["alignment"]["offset_frames"] for channel in channels]
    input_offset = (offsets[1] + offsets[2]) / 2
    latency = {
        "guitar_input_to_usb_frames": input_offset - offsets[0],
        "guitar_input_to_usb_ms": (input_offset - offsets[0]) * 1000 / RATE,
        "guitar_input_to_physical_output_frames": offsets[3] - offsets[0],
        "guitar_input_to_physical_output_ms": (offsets[3] - offsets[0]) * 1000 / RATE,
        "usb_capture_to_physical_output_frames": offsets[3] - input_offset,
        "usb_capture_to_physical_output_ms": (offsets[3] - input_offset) * 1000 / RATE,
    }
    usb_response = channels[1]["measurement"]["response_points"]
    output_response = channels[3]["measurement"]["response_points"]
    differential = [{"hz": output["hz"],
                     "relative_db": output["relative_db"] - usb["relative_db"]}
                    for usb, output in zip(usb_response, output_response)]
    values = [point["relative_db"] for point in differential]
    result = {
        "schema": "line6-tt-phase9-roundtrip-measurement-v1",
        "capture_sha256": capture_hash,
        "session_sha256": hashlib.sha256(args.session.read_bytes()).hexdigest(),
        "stimulus_sha256": stimulus_hash,
        "physical_output": session["physical_output"],
        "topology": session["topology"],
        "channels": channels,
        "latency": latency,
        "physical_output_vs_usb": {
            "min_db": min(values), "max_db": max(values),
            "peak_to_peak_db": max(values) - min(values), "points": differential,
        },
        "accepted": False,
        "note": "Acceptance requires reviewed thresholds and repetition; this report preserves direct measurements only.",
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"report={args.output}")
    print(json.dumps({"latency": latency,
                      "output_response_peak_to_peak_db": result["physical_output_vs_usb"]["peak_to_peak_db"]},
                     indent=2))


if __name__ == "__main__":
    main()
