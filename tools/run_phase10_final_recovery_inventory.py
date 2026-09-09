#!/usr/bin/env python3
"""Record the final non-writing Tone+Tap recovery acceptance gate."""

import argparse
import json
import re
import subprocess
from pathlib import Path


EXPECTED_TYPES = [2, 3, 2, 2, 6, 6]
EXPECTED_VERSION = 0x02610000


def run(arguments):
    return subprocess.check_output(
        [str(item) for item in arguments], text=True, stderr=subprocess.STDOUT
    ).strip()


def parse_inventory(output):
    rows = []
    for line in output.splitlines():
        fields = {
            key: value
            for key, value in re.findall(r"([a-z0-9_]+)=([^\s]+)", line)
        }
        if "image_id" in fields:
            rows.append({
                "image_id": int(fields["image_id"], 0),
                "status": int(fields["status"], 0),
                "version": int(fields["version"], 0),
                "type": int(fields["type"], 0),
                "device_id": int(fields["device_id"], 0),
            })
    if [row["image_id"] for row in rows] != list(range(6)):
        raise ValueError("inventory must contain image IDs 0 through 5 exactly once")
    for row, expected_type in zip(rows, EXPECTED_TYPES):
        if row["status"] != 1:
            raise ValueError(f"image {row['image_id']} is not healthy")
        if row["version"] != EXPECTED_VERSION:
            raise ValueError(f"image {row['image_id']} is not stock version 2.61")
        if row["type"] != expected_type or row["device_id"] != 4:
            raise ValueError(f"image {row['image_id']} identity mismatch")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--client", type=Path, default=Path("target/release/line6-tt"))
    parser.add_argument("--confirm-tone-tap-recovery", action="store_true")
    args = parser.parse_args()
    if not args.confirm_tone_tap_recovery:
        parser.error("requires --confirm-tone-tap-recovery after a distinct Tone+Tap boot")
    if args.output.exists():
        parser.error(f"refusing to overwrite {args.output}")

    protocol = run([args.client, "update-protocol"])
    if "protocol=1 small_word=4 large_word=4 max_container_word=4" not in protocol:
        parser.error("the TT is not in authoritative Tone+Tap recovery mode")

    inventory = run([
        args.client,
        "--allow-recovery-state-change",
        "update-inventory",
    ])
    rows = parse_inventory(inventory)
    report = {
        "schema": "line6-tt-final-recovery-inventory-v1",
        "writes": False,
        "forbidden_operations_sent": [],
        "protocol": protocol,
        "inventory_raw": inventory,
        "images": rows,
        "teardown": "update-inventory completed command-10 via with_update_session",
        "conclusion": "stock 2.61 recovery inventory accepted without image data",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
