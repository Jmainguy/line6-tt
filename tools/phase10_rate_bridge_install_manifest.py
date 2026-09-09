#!/usr/bin/env python3
"""Emit the fail-closed physical installation and 48-kHz bring-up contract."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

SCHEMATIC_SHA256 = "80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e"
TCA9536_SHA256 = "96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(schematic: Path, datasheet: Path) -> dict[str, object]:
    if digest(schematic) != SCHEMATIC_SHA256 or digest(datasheet) != TCA9536_SHA256:
        raise ValueError("source hash mismatch")
    return {
        "format": "amplifi-tt-rate-bridge-install-v1",
        "authorized": False,
        "alternate_rate_flash_authorized": False,
        "target_order": [96000, 192000],
        "excluded_rates": [32000, 44100, 64000, 88200, 176400],
        "part": {
            "orderable": "TCA9536DGK",
            "package": "8-pin VSSOP (DGK)",
            "address_7bit": "0x41",
            "pins": {"P0": 1, "P1": 2, "P2": 3, "GND": 4,
                     "P3_INT": 5, "SCL": 6, "SDA": 7, "VCC": 8},
        },
        "passives": {
            "decoupling": "0.1 uF ceramic directly between VCC and GND",
            "series": "four 1 kohm resistors, one between a paired output and each converter pin",
            "default_low": "four 10 kohm resistors, one from each isolated converter pin to ground",
        },
        "board_connections": {
            "SCL": "TP_SCL / I2C_BUS_SCL",
            "SDA": "TP_SDA / I2C_BUS_SDA",
            "VCC": "measured +3.3 V rail pad; do not select by appearance alone",
            "GND": "measured digital ground pad",
            "P0_double_speed": ["U8 CS4272 M1 pin 12", "U9 CS4392 M3 pin 7"],
            "P1_quad_speed": ["U8 CS4272 M0 pin 11", "U9 CS4392 M2 pin 8"],
        },
        "isolation": {
            "method": "lift each of the four converter mode pins from its direct ground pad; do not drive an intact ground strap",
            "continuity_gate": "with power removed, each lifted pin must be open to board ground before wiring",
            "neighbor_gate": "each lifted pin must remain open to both adjacent package pins",
        },
        "power_off_acceptance": [
            "no short between +3.3 V and ground",
            "each converter mode pin measures 10 kohm nominal to ground",
            "P0/P1 paths each include their individual 1 kohm series resistors",
            "SCL and SDA are not shorted together or to either rail",
        ],
        "first_power_acceptance": {
            "firmware": "unchanged known-good 48-kHz firmware only",
            "agent_commands": "none until normal USB/audio boot passes",
            "required": [
                "all four mode pins remain below 0.3 V before expander configuration",
                "normal USB playback and capture enumerate at 48 kHz",
                "guitar and computer playback remain audible",
                "no abnormal converter heating or supply sag",
            ],
        },
        "commanded_48_acceptance": [
            "read TCA output/config/special/input power-up state",
            "command state 00 only while CODEC_RESET is asserted",
            "read back input bits 1:0 as 00",
            "restore the exact LPC I2C0 baseline",
            "repeat USB/audio regression before admitting 96 kHz",
        ],
        "sources": {"schematic_sha256": SCHEMATIC_SHA256,
                    "tca9536_datasheet_sha256": TCA9536_SHA256},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("schematic", type=Path)
    parser.add_argument("datasheet", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(build(args.schematic, args.datasheet), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
