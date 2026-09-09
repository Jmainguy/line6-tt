#!/usr/bin/env python3
"""Derive PCG-A register candidates for the TT's 48/96/192-kHz family."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


IMAGE_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
MCLK_HZ = 24_576_000
PCG = {
    "CTLA0": {"address": 0x24C0, "load_pm": 0x8CF20, "write_pm": 0x8CF21},
    "CTLA1": {"address": 0x24C1, "load_pm": 0x8CF1C, "write_pm": 0x8CF1D},
    "PW1": {"address": 0x24C4, "load_pm": 0x8CF1E, "write_pm": 0x8CF1F},
}


def pcg_values(rate: int) -> dict[str, int]:
    if rate not in (48_000, 96_000, 192_000):
        raise ValueError("rate must be 48000, 96000, or 192000")
    fs_div = MCLK_HZ // rate
    serial_clock_hz = rate * 64
    clk_div = MCLK_HZ // serial_clock_hz
    if MCLK_HZ % rate or MCLK_HZ % serial_clock_hz:
        raise ValueError("clock family is not integral")
    phase = clk_div // 2
    pulse_width = fs_div // 2
    return {
        "rate_hz": rate,
        "mclk_hz": MCLK_HZ,
        "frame_sync_divisor": fs_div,
        "serial_clock_divisor": clk_div,
        "serial_clocks_per_frame": 64,
        "frame_sync_phase": phase,
        "frame_sync_pulse_width": pulse_width,
        "pcg_ctla0": 0xC0000000 | fs_div,
        "pcg_ctla1": 0xC0000000 | (phase << 20) | clk_div,
        # Preserve the stock PCG-B half of the shared PW1 register.
        "pcg_pw1": 0x01000000 | pulse_width,
    }


def manifest(image: bytes) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if digest != IMAGE_SHA256:
        raise ValueError("expected exact stock SHARC image 4")
    modes = {str(rate): pcg_values(rate) for rate in (48_000, 96_000, 192_000)}
    if (modes["48000"]["pcg_ctla0"], modes["48000"]["pcg_ctla1"],
            modes["48000"]["pcg_pw1"]) != (0xC0000200, 0xC0400008, 0x01000100):
        raise ValueError("derived stock PCG-A values do not match image")
    return {
        "format": "amplifi-tt-sharc-rate-manifest-v1",
        "image_sha256": digest,
        "physical_master_clock_hz": MCLK_HZ,
        "registers": PCG,
        "modes": modes,
        "first_live_target_hz": 96_000,
        "second_target_after_rollback_gate_hz": 192_000,
        "partial_patch_authorized": False,
        "unresolved_coherent_layers": [
            "converter speed-mode control",
            "SPORT and DMA scheduling/buffer geometry",
            "LPC I2S and DMA timing",
            "USB descriptors, endpoint ceilings, feedback, and host negotiation",
            "DSP algorithms whose coefficients or time constants assume 48 kHz",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(manifest(args.image.read_bytes()), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
