#!/usr/bin/env python3
"""Verify the exact LPC I2S0 clock-role configuration in stock TT 2.61."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


IMAGE_SHA256 = "8fec46953baf78e1e9d451ada9d8fca01d10231134554444d48456d192216d96"
MANUAL_SHA256 = "86dc2c63ae98b4beaa359e992a66a196f2a50af39bb8b45a9314caf5c0fa0880"
FUNCTION_OFFSET = 0x6568
FUNCTION_BYTES = bytes.fromhex(
    "08b5154b54221a601449154b033a12205a6088609a600121513a0638fdf762ff"
    "104b40f2e37210491a6000230b6041f8342c0e4a0621116042f81c3c42f8183c"
    "42f8103c42f80c3c42f8083c42f8043c42f8143c08bd00bf"
)
POINTERS_OFFSET = 0x65C0
POINTERS = (0x40086300, 0x40086380, 0x40086180,
            0x400A2004, 0x400A2034, 0x400A2030)


def analyze(image: bytes, manual: bytes) -> dict[str, object]:
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise ValueError("unexpected exact stock LPC image payload")
    if hashlib.sha256(manual).hexdigest() != MANUAL_SHA256:
        raise ValueError("unexpected NXP UM10430 text")
    if image[FUNCTION_OFFSET:FUNCTION_OFFSET + len(FUNCTION_BYTES)] != FUNCTION_BYTES:
        raise ValueError("I2S0 initializer bytes changed")
    pointers = tuple(int.from_bytes(image[POINTERS_OFFSET + i:POINTERS_OFFSET + i + 4], "little")
                     for i in range(0, 24, 4))
    if pointers != POINTERS:
        raise ValueError("I2S0 initializer literal pool changed")

    text = manual.decode("utf-8")
    required = (
        "When 0, the interface is in master mode. When 1, the interface is in slave",
        "When 1, enables 4-pin mode",
        "The I2S interface can transmit and receive 8-bit, 16-bit or 32-bit stereo or mono audio",
    )
    if not all(sentence in text for sentence in required):
        raise ValueError("authoritative I2S field definition missing")

    config = 0x7E3
    return {
        "format": "amplifi-tt-lpc-rate-path-v1",
        "image_sha256": IMAGE_SHA256,
        "manual_sha256": MANUAL_SHA256,
        "initializer_runtime_address": 0x10006568,
        "register_values": {
            "DAO": config,
            "DAI": config,
            "TXMODE": 6,
            "RXMODE": 0,
            "TXRATE": 0,
            "RXRATE": 0,
            "TXBITRATE": 0,
            "RXBITRATE": 0,
        },
        "decoded_contract": {
            "word_width_bits": 32,
            "channels": 2,
            "tx_slave": True,
            "rx_slave": True,
            "word_select_half_period_clocks": 32,
            "serial_clocks_per_frame": 64,
            "tx_uses_rx_clock": True,
            "shared_clock_and_word_select_4_pin_mode": True,
            "lpc_generates_mclk_or_bit_clock": False,
        },
        "rate_consequence": (
            "I2S0 consumes externally supplied SCK/WS and its data framing remains 32-bit stereo/64-Fs. "
            "No LPC I2S fractional-rate or bit-rate register changes are required for 96 or 192 kHz; "
            "the external cadence and downstream DMA/USB service rate must change coherently."
        ),
        "partial_patch_authorized": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("manual", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.image.read_bytes(), args.manual.read_bytes()),
                          indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
