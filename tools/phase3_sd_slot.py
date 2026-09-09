#!/usr/bin/env python3
"""Install or roll back the Phase-3 MainCode slot with exact physical readback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import zlib

from acquire_microsd import device_size, lsblk, resolve_source
from build_custom_card_image import decoded_archive
from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot
from l6ia_inventory import Archive, reverse_words


STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
PHASE3_TMF = Path(
    "evidence/derived/firmware/phase3/candidate/"
    "ToneMatchDesktop_v2_61_00_phase3-readonly-monitor.tmf"
)
STOCK_TMF_SHA256 = "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"
PHASE3_TMF_SHA256 = "64b7419fa7977146de7ed7e8b7b7c0b365f9aea616e7fe2593fb5563e494f488"
STOCK_IMAGE_SHA256 = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
PHASE3_IMAGE_SHA256 = "db5b9978e1d41ea84bed19df1bc27fff7e6f9f4811d44d6ede07710768b4a2c2"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def image0(path: Path, expected_tmf: str, expected_image: str) -> bytes:
    raw = path.resolve(strict=True).read_bytes()
    if sha256(raw) != expected_tmf:
        raise RuntimeError(f"TMF hash mismatch for {path}")
    archive_data = decoded_archive(raw)
    archive = Archive.parse(archive_data)
    image = archive.images[0]
    decoded = reverse_words(
        archive_data[image.payload_offset : image.payload_offset + image.payload_length]
    )
    if sha256(decoded) != expected_image:
        raise RuntimeError(f"decoded image-0 hash mismatch for {path}")
    return decoded


def patch_slot(fd: int, expected_current: str, desired: bytes) -> dict[str, object]:
    version, current = read_slot(fd, 0, SLOT_OFFSETS[0])
    current_hash = sha256(current)
    if version != PINNED_FIRMWARE_VERSION or current_hash != expected_current:
        raise RuntimeError(
            f"slot 0 is not the confirmed source: version=0x{version:08x} sha256={current_hash}"
        )
    write_slot(fd, 0, SLOT_OFFSETS[0], len(current), PINNED_FIRMWARE_VERSION, desired)
    os.fsync(fd)
    readback_version, readback = read_slot(fd, 0, SLOT_OFFSETS[0])
    if readback_version != PINNED_FIRMWARE_VERSION or readback != desired:
        raise RuntimeError("physical slot-0 readback mismatch")
    return {
        "version": f"0x{readback_version:08x}",
        "previous_bytes": len(current),
        "previous_sha256": current_hash,
        "payload_bytes": len(readback),
        "payload_crc32": f"0x{zlib.crc32(readback) & 0xffffffff:08x}",
        "payload_sha256": sha256(readback),
        "full_physical_readback": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("install", "rollback"))
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-current-sha256", required=True)
    parser.add_argument("--confirm-desired-sha256", required=True)
    args = parser.parse_args()

    if args.mode == "install":
        desired = image0(PHASE3_TMF, PHASE3_TMF_SHA256, PHASE3_IMAGE_SHA256)
        expected_current = STOCK_IMAGE_SHA256
        expected_desired = PHASE3_IMAGE_SHA256
    else:
        desired = image0(STOCK_TMF, STOCK_TMF_SHA256, STOCK_IMAGE_SHA256)
        expected_current = PHASE3_IMAGE_SHA256
        expected_desired = STOCK_IMAGE_SHA256
    if args.confirm_current_sha256 != expected_current:
        raise RuntimeError("current image confirmation mismatch")
    if args.confirm_desired_sha256 != expected_desired:
        raise RuntimeError("desired image confirmation mismatch")

    target, identity, _ = resolve_source(args.target, lsblk())
    if args.confirm_device != str(target):
        raise RuntimeError(f"--confirm-device must exactly equal {target}")
    if bool(identity.get("ro")):
        raise RuntimeError("target is read-only")
    fd = os.open(target, os.O_RDWR | os.O_CLOEXEC | os.O_SYNC)
    try:
        size_before = device_size(fd)
        if size_before != int(identity["size"]):
            raise RuntimeError("target size changed after inventory")
        result = patch_slot(fd, expected_current, desired)
    finally:
        os.close(fd)

    print(json.dumps({
        "mode": args.mode,
        "target": str(target),
        "identity": identity,
        "slot_offset": SLOT_OFFSETS[0],
        **result,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
