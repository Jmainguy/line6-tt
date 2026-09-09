#!/usr/bin/env python3
"""Verify the physical sources behind the Phase-10 96/192-kHz gate."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


SOURCES = {
    "adsp21489_photo": (
        "evidence/source/board-photos-20260909/codex-clipboard-d9116b9a-3512-4b9e-b3db-13df9de8e8c3.jpg",
        "a9ca1a58be9cfff84d415fcaad5b4cbde43828985495ab7690372f9fb95fb834",
    ),
    "cs4272_photo": (
        "evidence/source/board-photos-20260909/codex-clipboard-302caeb6-1277-4e6e-a93d-767c304ac06f.jpg",
        "5812b96e8199dee3f587ac9c5168b39f9c0396dd4a4dd01029d8fe89b340ad95",
    ),
    "cs4392_photo": (
        "evidence/source/board-photos-20260909/codex-clipboard-36c069be-e173-444c-afba-56877a702b94.jpg",
        "7441ae877e4e94165ea4104ac05f959272b644584b406832dd5963683664b70d",
    ),
    "oscillator_photo": (
        "evidence/source/board-photos-20260909/codex-clipboard-cffce9b4-1d70-4daf-bdeb-0ff55d5aa8de.jpg",
        "f0dd0614a93a20c1ab850f8b87cfbb3c3960e3114dd236bcbdba01adefe6cccd",
    ),
    "cs4272_datasheet": (
        "evidence/source/datasheets/CS4272_F1.pdf",
        "327f2c90d446aece634ab2c5d6436ca00e75bfc64c27b85dbadf43564cbbbada",
    ),
    "cs4392_datasheet": (
        "evidence/source/datasheets/CS4392_F1.pdf",
        "9aae39d1ce1464540381429b00e0917c56e9b6ea370f44f86280e0a24dff736a",
    ),
}


def inventory(root: Path) -> dict[str, object]:
    checked = {}
    for name, (relative, expected) in SOURCES.items():
        path = root / relative
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"{name} SHA-256 mismatch")
        checked[name] = {"path": relative, "sha256": actual}

    rates = []
    for rate, ratio, mode in ((48_000, 512, "single"),
                              (96_000, 256, "double"),
                              (192_000, 128, "quad")):
        if rate * ratio != 24_576_000:
            raise AssertionError("invalid clock-ratio table")
        rates.append({"sample_rate_hz": rate, "mclk_lrck_ratio": ratio,
                      "converter_mode": mode})

    return {
        "format": "amplifi-tt-board-component-inventory-v1",
        "sources": checked,
        "components": {
            "U3": "ADSP-21489",
            "U5": "TXC oscillator marked 24.576 MHz",
            "U8": "CS4272-CZZ stereo ADC/DAC",
            "U9": "CS4392-KZZ stereo DAC",
        },
        "master_clock_hz": 24_576_000,
        "supported_target_ratios": rates,
        "implementation_order": [96_000, 192_000],
        "not_proved": [
            "U5-to-DAI_P14 electrical continuity",
            "U8/U9 control-bus endpoint and chip selects",
            "working alternate-rate firmware",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(inventory(args.root), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
