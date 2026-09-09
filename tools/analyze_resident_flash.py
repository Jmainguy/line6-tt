#!/usr/bin/env python3
"""Inventory the comparative AMPLIFi 75 512-KiB SPI dump without modifying it."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from amplifi_firmware import validate_image


CAPACITY = 0x80000
BOOT_REGION = (0x00000, 0x10000)
BANK_A = (0x10000, 0x30000)
BANK_B = (0x40000, 0x60000)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def last_not(data: bytes, value: int) -> int | None:
    positions = (index for index, byte in enumerate(data) if byte != value)
    return max(positions, default=None)


def differing_offsets(a: bytes, b: bytes) -> list[int]:
    if len(a) != len(b):
        raise ValueError("comparison ranges differ in size")
    return [index for index, (left, right) in enumerate(zip(a, b)) if left != right]


def packaged_spifi_layout(main: bytes, recovery: bytes) -> dict[str, object]:
    validate_image(main)
    validate_image(recovery)
    main_split = struct.unpack_from("<I", main, 4)[0]
    recovery_split = struct.unpack_from("<I", recovery, 4)[0]
    if main_split != recovery_split:
        raise ValueError("main/recovery primary boundaries differ")
    entries = []
    for name, image, expected_bank in (
        ("main", main, BANK_A),
        ("recovery", recovery, BANK_B),
    ):
        base = struct.unpack_from("<I", image, 0x2C)[0]
        flash_offset = base - 0x14000000
        size = len(image) - main_split
        entries.append(
            {
                "name": name,
                "runtime": [base, base + size],
                "u6_offset_if_spifi_mapped": [flash_offset, flash_offset + size],
                "fits_comparative_bank": (
                    flash_offset >= expected_bank[0]
                    and flash_offset + size <= expected_bank[1]
                ),
                "secondary_sha256": sha256(image[main_split:]),
            }
        )
    return {
        "spifi_window_base": 0x14000000,
        "primary_split": main_split,
        "images": entries,
        "secondary_different_bytes": sum(
            left != right
            for left, right in zip(main[main_split:], recovery[recovery_split:])
        ),
    }


def decoded_slot_payload(slot: bytes) -> bytes:
    if len(slot) < 0x200:
        raise ValueError("raw SD slot is shorter than its 512-byte header")
    magic, _version, stored_crc, size = struct.unpack_from("<4I", slot)
    if magic != 0x56112603:
        raise ValueError("raw SD slot magic is invalid")
    end = 0x200 + size
    if end > len(slot):
        raise ValueError("raw SD slot payload is truncated")
    payload = slot[0x200:end]
    import zlib

    if zlib.crc32(payload) & 0xFFFFFFFF != stored_crc:
        raise ValueError("raw SD slot payload CRC is invalid")
    return payload


def comparative_slot_correlation(data: bytes, main_slot: bytes, recovery_slot: bytes) -> dict[str, object]:
    result = []
    for name, slot, flash_offset in (
        ("main", main_slot, BANK_A[0]),
        ("recovery", recovery_slot, BANK_B[0]),
    ):
        image = decoded_slot_payload(slot)
        validate_image(image)
        split = struct.unpack_from("<I", image, 4)[0]
        secondary = image[split:]
        resident = data[flash_offset : flash_offset + len(secondary)]
        result.append(
            {
                "name": name,
                "flash_offset": flash_offset,
                "length": len(secondary),
                "sd_secondary_sha256": sha256(secondary),
                "spi_range_sha256": sha256(resident),
                "byte_identical": secondary == resident,
            }
        )
    return {"images": result, "all_byte_identical": all(item["byte_identical"] for item in result)}


def analyze(
    data: bytes,
    main: bytes | None = None,
    recovery: bytes | None = None,
    comparative_main_slot: bytes | None = None,
    comparative_recovery_slot: bytes | None = None,
) -> dict[str, object]:
    if len(data) != CAPACITY:
        raise ValueError(f"expected 512-KiB dump, got {len(data)} bytes")

    boot = data[slice(*BOOT_REGION)]
    bank_a = data[slice(*BANK_A)]
    bank_b = data[slice(*BANK_B)]
    bank_diffs = differing_offsets(bank_a, bank_b)
    shared_tail_diffs = differing_offsets(bank_a[0x10000:], bank_b[0x10000:])
    initial_sp, reset_vector = struct.unpack_from("<II", data)

    result = {
        "format": "line6-comparative-resident-spi-analysis-v1",
        "scope": "third-party AMPLIFi 75; never TT-flashable evidence",
        "size": len(data),
        "sha256": sha256(data),
        "vector": {
            "initial_sp": initial_sp,
            "reset_vector": reset_vector,
            "thumb_reset": bool(reset_vector & 1),
        },
        "boot_region": {
            "range": list(BOOT_REGION),
            "sha256": sha256(boot),
            "last_non_ff": last_not(boot, 0xFF),
            "copyright_offset": data.find(b"<BOOTCODE: Copyright 2013 Line 6"),
        },
        "bank_a": {"range": list(BANK_A), "sha256": sha256(bank_a)},
        "bank_b": {"range": list(BANK_B), "sha256": sha256(bank_b)},
        "bank_comparison": {
            "different_bytes": len(bank_diffs),
            "first_differences": bank_diffs[:64],
            "last_difference": bank_diffs[-1] if bank_diffs else None,
            "second_64k_different_bytes": len(shared_tail_diffs),
            "second_64k_identical": not shared_tail_diffs,
        },
        "erased_ranges": [
            {"range": [0x30000, 0x40000], "all_ff": data[0x30000:0x40000] == b"\xff" * 0x10000},
            {"range": [0x60000, 0x80000], "all_ff": data[0x60000:0x80000] == b"\xff" * 0x20000},
        ],
    }
    if (main is None) != (recovery is None):
        raise ValueError("main and recovery images must be supplied together")
    if main is not None and recovery is not None:
        result["tt_packaged_spifi_correlation"] = packaged_spifi_layout(main, recovery)
    if (comparative_main_slot is None) != (comparative_recovery_slot is None):
        raise ValueError("comparative main/recovery slots must be supplied together")
    if comparative_main_slot is not None and comparative_recovery_slot is not None:
        result["comparative_sd_to_spi_correlation"] = comparative_slot_correlation(
            data, comparative_main_slot, comparative_recovery_slot
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tt-main", type=Path)
    parser.add_argument("--tt-recovery", type=Path)
    parser.add_argument("--comparative-main-slot", type=Path)
    parser.add_argument("--comparative-recovery-slot", type=Path)
    args = parser.parse_args()
    result = analyze(
        args.dump.read_bytes(),
        args.tt_main.read_bytes() if args.tt_main else None,
        args.tt_recovery.read_bytes() if args.tt_recovery else None,
        args.comparative_main_slot.read_bytes() if args.comparative_main_slot else None,
        args.comparative_recovery_slot.read_bytes() if args.comparative_recovery_slot else None,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"output={args.output}")
    print(f"sha256={sha256(args.output.read_bytes())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
