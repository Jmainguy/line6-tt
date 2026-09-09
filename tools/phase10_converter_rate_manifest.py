#!/usr/bin/env python3
"""Emit the fail-closed CS4272/CS4392 48/96/192-kHz mode manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


IMAGE4_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
SCHEMATIC_SHA256 = "80e4927e188a0ac4f02949aad9c33acd8926a328e44e71fa090ad37775a8e58e"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(image: Path, cs4272: Path, cs4392: Path) -> dict[str, object]:
    if sha256(image) != IMAGE4_SHA256:
        raise ValueError("expected exact stock SHARC image 4")
    return {
        "format": "amplifi-tt-converter-rate-manifest-v1",
        "stock_sharc_image_sha256": IMAGE4_SHA256,
        "scope": [48000, 96000, 192000],
        "priority": [96000, 192000],
        "excluded": [32000, 44100, 64000, 88200, 176400],
        "clock_hz": 24576000,
        "datasheets": {
            "CS4272": {"sha256": sha256(cs4272)},
            "CS4392": {"sha256": sha256(cs4392)},
        },
        "board_wiring": {
            "source": "official Line 6 P31-1 Main Rev A schematic, sheet 6 CODECS",
            "schematic_sha256": SCHEMATIC_SHA256,
            "converter_mode": "standalone I2S slave",
            "CS4272": {
                "M1_M0": "00",
                "I2S_LJ": "0",
                "rate": "4-50 kHz",
                "mode_pins": "hard-strapped to DGND",
            },
            "CS4392": {
                "M3_M2_M1_M0": "0000",
                "rate": "single-speed",
                "mode_pins": "hard-strapped to AGND",
            },
            "CODEC_RESET_owner": "ADSP-21489 DPI13",
            "firmware_only_dynamic_rate_switch": False,
        },
        "rates": {
            "48000": {
                "mclk_ratio": 512,
                "speed": "single",
                "CS4272": {"standalone_M1_M0": ["00", "01"], "control_reg01_mask_c0": "00"},
                "CS4392": {"standalone_M3_M2": "00", "control_reg01_mask_03": "00"},
            },
            "96000": {
                "mclk_ratio": 256,
                "speed": "double",
                "CS4272": {"standalone_M1_M0": "10", "control_reg01_mask_c0": "80"},
                "CS4392": {"standalone_M3_M2": "10", "control_reg01_mask_03": "01"},
            },
            "192000": {
                "mclk_ratio": 128,
                "speed": "quad",
                "CS4272": {"standalone_M1_M0": "11", "control_reg01_mask_c0": "c0"},
                "CS4392": {"standalone_M3_M2": "11", "control_reg01_mask_03": "02"},
            },
        },
        "control_port_entry": {
            "spi_chip_address": "20",
            "CS4272": {"register": "07", "power_down_enable": "03"},
            "CS4392": {"register": "05", "power_down_enable": "30"},
        },
        "static_bus_result": {
            "TWI_direct_references": 0,
            "SPI_A_role": "SHARC-to-LPC outbound transport DMA/service half",
            "SPI_B_role": "LPC-to-SHARC inbound transport DMA/parser half",
            "literal_converter_transactions_found": False,
        },
        "unresolved_gate": (
            "choose and validate a reversible board restrap or GPIO-controlled "
            "mode-pin modification before any 96-kHz firmware is flashed"
        ),
        "mutation_authorized": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("cs4272", type=Path)
    parser.add_argument("cs4392", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(build(args.image, args.cs4272, args.cs4392), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
