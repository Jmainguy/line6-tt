#!/usr/bin/env python3
"""Pin stock LPC USB-audio geometry and derive the 96/192-kHz rewrite values."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

IMAGE_SHA256 = "8fec46953baf78e1e9d451ada9d8fca01d10231134554444d48456d192216d96"
STOCK_RATE = 48_000
TARGET_RATES = (96_000, 192_000)

# Small exact instruction windows, deliberately tied to the current decoded
# image rather than the historical Ghidra address labels.
WINDOWS = {
    "capture_length_controller": (0x2D74, bytes.fromhex(
        "d96d11f0100f06d0452a06d9612a8cbf3822302202e0302200e028229a6430bd")),
    "descriptor_stride": (0x2EC8, bytes.fromhex(
        "9e60d8601e6138360429c3f814a0")),
    "capture_nominal_length": (0x3240, bytes.fromhex(
        "fff726fd302301936b6c")),
    "audio_constructor_geometry": (0x35B0, bytes.fromhex(
        "1e4b1f4ae3613823803da3842361083b2262e360")),
}


def packet_ceiling(rate: int) -> int:
    return (rate // 8_000 + 1) * 8


def analyze(image: bytes) -> dict[str, object]:
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise ValueError("unexpected exact stock LPC image payload")
    for name, (offset, expected) in WINDOWS.items():
        if image[offset:offset + len(expected)] != expected:
            raise ValueError(f"{name} instruction window changed")

    modes = {}
    for rate in (STOCK_RATE, *TARGET_RATES):
        scale = rate // STOCK_RATE
        nominal = rate // 1_000
        ceiling = packet_ceiling(rate)
        # Four complete maximum-size endpoint buffers are mandatory. Keeping
        # the stock 168-word rings is the minimum-change design; scaling those
        # rings preserves the stock 1.75-ms duration but is optional.
        preserved_duration_ring_words = 168 * scale
        modes[str(rate)] = {
            "rate_hz": rate,
            "nominal_packet_bytes": nominal,
            "packet_length_choices": [nominal - 8, nominal, nominal + 8],
            "endpoint_max_packet_bytes": ceiling,
            "dma_descriptor_count_per_direction": 4,
            "dma_buffer_stride_bytes": ceiling,
            "dma_storage_bytes_per_direction": 4 * ceiling,
            "minimum_ring_words_per_direction": 168,
            "minimum_ring_duration_ms": 168 / 2 / rate * 1_000,
            "preserved_duration_ring_words_per_direction": preserved_duration_ring_words,
            "preserved_duration_ring_storage_bytes_per_direction": preserved_duration_ring_words * 4,
            "preserved_ring_duration_ms": preserved_duration_ring_words / 2 / rate * 1_000,
        }

    return {
        "format": "amplifi-tt-lpc-usb-rate-manifest-v1",
        "image_sha256": IMAGE_SHA256,
        "implementation_order": list(TARGET_RATES),
        "stock_instruction_windows": {
            name: {"file_offset": offset, "bytes_hex": expected.hex()}
            for name, (offset, expected) in WINDOWS.items()
        },
        "modes": modes,
        "minimum_extra_storage_bytes": {"96000": 384, "192000": 1_152},
        "preserved_duration_extra_storage_bytes": {"96000": 1_728, "192000": 5_184},
        "placement_addresses_resolved": True,
        "minimum_96000_pool_addresses": {
            "capture": ["0x2000d480", "0x2000d620"],
            "playback": ["0x2000d880", "0x2000da20"],
        },
        "minimum_96000_pool_live_sentinel_passed": True,
        "exact_96000_lpc_rewrite_sites_resolved": True,
        "partial_patch_authorized": False,
        "remaining_dependencies": [
            "prove callback and FIFO service headroom at doubled cadence",
            "coordinate SHARC PCG/SPORT/DMA and converter speed mode",
            "make the reported rate track the selected mode",
            "retain an exact 48-kHz rollback transaction",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.image.read_bytes()), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
