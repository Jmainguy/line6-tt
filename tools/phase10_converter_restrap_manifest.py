#!/usr/bin/env python3
"""Emit the fail-closed physical converter-rate strap contract."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


SCHEMATIC_SHA256 = "80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(schematic: Path) -> dict[str, object]:
    if sha256(schematic) != SCHEMATIC_SHA256:
        raise ValueError("expected exact official P31-1 Main Rev A schematic")
    return {
        "format": "amplifi-tt-converter-restrap-v1",
        "source": {
            "document": "Line 6 P31-1 ToneMatch Desktop MAIN Rev A",
            "part_number": "35-00-0570",
            "sheet": 6,
            "sheet_name": "CODECS",
            "sha256": SCHEMATIC_SHA256,
        },
        "electrical": {
            "logic_voltage_v": 3.3,
            "stock_mode": "standalone I2S slave, single speed",
            "rate_inputs_are_direct_ground_straps": True,
            "shared_reset": {"net": "CODEC_RESET", "owner": "ADSP-21489 DPI13"},
            "prohibition": "never drive a rate input high until isolated from its ground strap",
        },
        "pins": {
            "U8_M1": {"part": "CS4272-CZZ", "pin": 12},
            "U8_M0": {"part": "CS4272-CZZ", "pin": 11},
            "U9_M3": {"part": "CS4392-KZZ", "pin": 7},
            "U9_M2": {"part": "CS4392-KZZ", "pin": 8},
        },
        "states": {
            "48000": {"U8_M1": 0, "U8_M0": 0, "U9_M3": 0, "U9_M2": 0},
            "96000": {"U8_M1": 1, "U8_M0": 0, "U9_M3": 1, "U9_M2": 0},
            "192000": {"U8_M1": 1, "U8_M0": 1, "U9_M3": 1, "U9_M2": 1},
        },
        "paired_control_lines": {
            "double_speed": ["U8_M1", "U9_M3"],
            "quad_speed": ["U8_M0", "U9_M2"],
            "truth_table": {
                "00": 48000,
                "10": 96000,
                "11": 192000,
                "01": "invalid/not used",
            },
        },
        "fixed_96_minimum": {
            "pins_to_isolate_and_pull_high": ["U8_M1", "U9_M3"],
            "pins_left_grounded": ["U8_M0", "U9_M2"],
            "stock_firmware_compatible_after_mod": False,
        },
        "dynamic_switch_requirements": [
            "two boot-safe 3.3-V control outputs with defined-low reset state",
            "series/current limiting and no contention with the removed ground straps",
            "CODEC_RESET asserted while rate controls and clocks change",
            "matching LPC and SHARC rate state committed atomically",
            "hardware plus exact stock firmware rollback",
        ],
        "hardware_change_authorized": False,
        "firmware_flash_authorized": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("schematic", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(build(args.schematic), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
