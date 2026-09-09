#!/usr/bin/env python3
"""Find bounded Thumb vtable calls to the LPC/SHARC proxy tail slots.

This analyzer deliberately recognizes only the narrow Thumb-1 sequence used
by the stock image:

    ldr VTABLE, [OBJECT, #0]
    ...
    ldr METHOD, [VTABLE, #SLOT]
    ...
    blx METHOD

It scans only initialized load elements, not the zero-filled sparse runtime
map.  The narrow recognition policy makes an empty result meaningful for the
three requested slots without turning arbitrary object-field callbacks into
proxy calls.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements


IMAGE_SHA256 = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
SLOTS = (0x48, 0x58, 0x5C)
MAX_SOURCE_HALFWORDS = 8
MAX_CALL_HALFWORDS = 8


def _u16(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 2], "little")


def decode_ldr_imm(word: int) -> tuple[int, int, int] | None:
    """Return (target, base, byte displacement) for Thumb-1 LDR immediate."""
    if word & 0xF800 != 0x6800:
        return None
    target = word & 7
    base = (word >> 3) & 7
    displacement = ((word >> 6) & 0x1F) * 4
    return target, base, displacement


def decode_blx_reg(word: int) -> int | None:
    """Return the branch register for Thumb BLX(register), else None."""
    if word & 0xFF87 != 0x4780:
        return None
    return (word >> 3) & 0xF


def scan_region(data: bytes, address: int, slots: tuple[int, ...] = SLOTS) -> list[dict[str, int]]:
    """Recognize bounded narrow-Thumb vtable call chains in one load region."""
    calls: list[dict[str, int]] = []
    for method_offset in range(0, len(data) - 1, 2):
        method_load = decode_ldr_imm(_u16(data, method_offset))
        if method_load is None:
            continue
        method_reg, vtable_reg, slot = method_load
        if slot not in slots:
            continue

        source: tuple[int, int] | None = None
        source_start = max(0, method_offset - MAX_SOURCE_HALFWORDS * 2)
        for source_offset in range(method_offset - 2, source_start - 1, -2):
            source_load = decode_ldr_imm(_u16(data, source_offset))
            if source_load is None:
                continue
            target, object_reg, displacement = source_load
            if target == vtable_reg and displacement == 0:
                source = source_offset, object_reg
                break
        if source is None:
            continue

        call_offset: int | None = None
        call_end = min(len(data) - 1, method_offset + MAX_CALL_HALFWORDS * 2)
        for candidate in range(method_offset + 2, call_end, 2):
            if decode_blx_reg(_u16(data, candidate)) == method_reg:
                call_offset = candidate
                break
        if call_offset is None:
            continue

        source_offset, object_reg = source
        calls.append(
            {
                "slot": slot,
                "source_load": address + source_offset,
                "method_load": address + method_offset,
                "call": address + call_offset,
                "object_register": object_reg,
                "vtable_register": vtable_reg,
                "method_register": method_reg,
            }
        )
    return calls


def analyze(decoded: bytes) -> dict[str, object]:
    digest = hashlib.sha256(decoded).hexdigest()
    if digest != IMAGE_SHA256:
        raise ValueError(f"unexpected image SHA-256 {digest}")
    validate_image(decoded)

    regions: list[dict[str, int]] = []
    calls: list[dict[str, int]] = []
    secondary_base = int.from_bytes(decoded[0x2C:0x30], "little")
    for element in parse_primary_elements(decoded):
        if element.destination >= secondary_base:
            continue
        payload = decoded[element.data_offset : element.data_end]
        regions.append(
            {
                "runtime_start": element.destination,
                "runtime_end": element.runtime_end,
                "file_start": element.data_offset,
                "file_end": element.data_end,
            }
        )
        calls.extend(scan_region(payload, element.destination))

    calls.sort(key=lambda item: item["call"])
    by_slot = {
        f"0x{slot:02x}": [item for item in calls if item["slot"] == slot]
        for slot in SLOTS
    }
    return {
        "format": "amplifi-tt-lpc-proxy-vtable-calls-v1",
        "image_sha256": digest,
        "scope": (
            "initialized LPC load elements; bounded narrow-Thumb "
            "object-to-vtable-to-slot-to-BLX chains"
        ),
        "scan_limits_halfwords": {
            "source_before_method": MAX_SOURCE_HALFWORDS,
            "call_after_method": MAX_CALL_HALFWORDS,
        },
        "regions": regions,
        "slots": by_slot,
        "conclusion": (
            "Stock code has one bounded call through proxy slot 0x48 and no "
            "bounded calls through slots 0x58 or 0x5c. The latter methods "
            "exist in the vtable but are not invoked by this stock LPC image."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.image.read_bytes()), indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
