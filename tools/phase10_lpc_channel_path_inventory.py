#!/usr/bin/env python3
"""Prove the channel width of the stock USB-facing LPC audio path.

This is a static, read-only evidence combiner.  It deliberately distinguishes
"not implemented or addressable by stock firmware" from "physically absent".
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

SUMMARY_SHA256 = "95544067a29849c1c98a5588cfb03d129ece1e35069bda5dff72751b2032dc26"
MANUAL_SHA256 = "86dc2c63ae98b4beaa359e992a66a196f2a50af39bb8b45a9314caf5c0fa0880"
I2S0_ADDRESSES = [f"0x400a20{x:02x}" for x in range(0, 0x38, 4)]
MANUAL_STEREO_SENTENCE = (
    "The I2S interface can transmit and receive 8-bit, 16-bit or 32-bit stereo or mono audio"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def analyze(summary_bytes: bytes, manual_bytes: bytes) -> dict[str, object]:
    if sha256(summary_bytes) != SUMMARY_SHA256:
        raise ValueError("unexpected LPC peripheral summary")
    if sha256(manual_bytes) != MANUAL_SHA256:
        raise ValueError("unexpected NXP UM10430 text")

    summary = json.loads(summary_bytes)
    peripherals = summary["peripherals"]
    i2s0 = peripherals.get("I2S0")
    if i2s0 is None or i2s0["addresses"] != I2S0_ADDRESSES:
        raise ValueError("I2S0 register coverage changed")
    if (i2s0["references"], i2s0["reads"], i2s0["writes"]) != (45, 13, 31):
        raise ValueError("I2S0 reference counts changed")
    if "I2S1" in peripherals:
        raise ValueError("stock image unexpectedly has a direct I2S1 reference")

    manual = manual_bytes.decode("utf-8")
    if MANUAL_STEREO_SENTENCE not in manual:
        raise ValueError("authoritative LPC I2S channel-width sentence missing")

    return {
        "format": "amplifi-tt-lpc-channel-path-inventory-v1",
        "inputs": {
            "lpc_peripheral_summary_sha256": SUMMARY_SHA256,
            "nxp_um10430_text_sha256": MANUAL_SHA256,
        },
        "stock_usb_facing_audio_block": "I2S0",
        "i2s0_direct_references": i2s0["references"],
        "i2s0_registers": i2s0["addresses"],
        "i2s1_direct_references": 0,
        "lpc_i2s_channel_contract": "mono or stereo; no TDM/multichannel mode",
        "conclusion": (
            "The recovered stock USB audio engine has exactly one addressable LPC serial-audio "
            "path and that I2S block supports at most one stereo pair. More than two USB channels "
            "cannot be implemented by enlarging descriptors, packets, rings, or the existing I2S0 "
            "frame alone."
        ),
        "physical_limit_not_claimed": (
            "This does not prove I2S1 pins are unbonded or unconnected on the PCB. A second physical "
            "serial link would require independent board-net evidence and new pinmux/driver/SHARC routing."
        ),
        "device_accessed": False,
        "write_authorized": False,
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    report = analyze(
        (root / "evidence/derived/firmware/phase6-lpc-peripheral-summary.json").read_bytes(),
        (root / "evidence/reference/nxp/UM10430.txt").read_bytes(),
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
