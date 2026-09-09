#!/usr/bin/env python3
"""Reference-subtract two Phase 9 magnitude-response reports."""
import argparse
import hashlib
import json
from pathlib import Path


def report_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(reference, dut):
    if reference.get("schema") != "line6-tt-phase9-audio-measurement-v1" or \
       dut.get("schema") != "line6-tt-phase9-audio-measurement-v1":
        raise ValueError("inputs must be Phase 9 audio-measurement reports")
    if reference.get("stimulus_sha256") != dut.get("stimulus_sha256"):
        raise ValueError("reference and DUT stimulus hashes differ")
    if not reference.get("topology") or not dut.get("topology"):
        raise ValueError("both reports require exact topology descriptions")
    channels = []
    if len(reference["channels"]) != len(dut["channels"]):
        raise ValueError("reference and DUT channel counts differ")
    for reference_channel, dut_channel in zip(reference["channels"], dut["channels"]):
        reference_points = reference_channel["response_points"]
        dut_points = dut_channel["response_points"]
        if [point["hz"] for point in reference_points] != \
           [point["hz"] for point in dut_points]:
            raise ValueError("reference and DUT frequency grids differ")
        points = [{"hz": dut_point["hz"],
                   "relative_db": dut_point["relative_db"] - reference_point["relative_db"]}
                  for reference_point, dut_point in zip(reference_points, dut_points)]
        values = [point["relative_db"] for point in points]
        channels.append({"min_db": min(values), "max_db": max(values),
                         "peak_to_peak_db": max(values) - min(values),
                         "points": points})
    return channels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("dut", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite {args.output}")
    reference = json.loads(args.reference.read_text())
    dut = json.loads(args.dut.read_text())
    result = {
        "schema": "line6-tt-phase9-reference-subtracted-v1",
        "reference_report": str(args.reference),
        "reference_report_sha256": report_hash(args.reference),
        "dut_report": str(args.dut),
        "dut_report_sha256": report_hash(args.dut),
        "stimulus_sha256": dut.get("stimulus_sha256"),
        "channels": compare(reference, dut),
        "clean_path_proven": False,
        "note": "Reference-subtracted 30-Hz--18-kHz magnitude. Absolute gain and THD+N require level-matched acquisition.",
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"report={args.output}")
    for index, channel in enumerate(result["channels"]):
        print(f"channel={index} peak_to_peak_db={channel['peak_to_peak_db']:.6f}")


if __name__ == "__main__":
    main()
