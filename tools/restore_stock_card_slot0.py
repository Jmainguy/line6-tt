#!/usr/bin/env python3
"""Guardedly restore official 2.61 MainCode into only the TT slot-0 envelope."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from acquire_microsd import device_size, lsblk, resolve_source
from build_stock_card_image import (
    PINNED_FIRMWARE_VERSION,
    PINNED_L6IA_SHA256,
    SLOT_OFFSETS,
    SLOT_PAYLOAD_OFFSET,
    read_slot,
    write_slot,
)
from l6ia_inventory import Archive, reverse_words


CONFIRMATION = "RESTORE-TT-STOCK-MAINCODE-SLOT0"
EXPECTED_CURRENT_V2_SHA256 = (
    "91a01e20edcc4235b15ce2954670fc9e1dd65ff058d90629545daee719e7c531"
)
EXPECTED_STOCK_SHA256 = (
    "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
)
EXPECTED_CARD_SIZE = 3_965_190_144


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_stock_slot(archive_path: Path) -> bytes:
    data = archive_path.read_bytes()
    if sha256(data) != PINNED_L6IA_SHA256:
        raise RuntimeError("official archive SHA-256 does not match pinned stock 2.61")
    archive = Archive.parse(data)
    image = archive.images[0]
    if image.firmware_version != PINNED_FIRMWARE_VERSION:
        raise RuntimeError("official archive image 0 is not version 2.61")
    payload = reverse_words(
        data[image.payload_offset : image.payload_offset + image.payload_length]
    )
    if sha256(payload) != EXPECTED_STOCK_SHA256:
        raise RuntimeError("official archive image 0 payload hash mismatch")
    return payload


def restore_and_verify(target: Path, stock: bytes) -> dict[str, object]:
    fd = os.open(target, os.O_RDWR | os.O_CLOEXEC | os.O_SYNC)
    try:
        version, current = read_slot(fd, 0, SLOT_OFFSETS[0])
        current_hash = sha256(current)
        if version != PINNED_FIRMWARE_VERSION:
            raise RuntimeError(f"current slot version is not 2.61: 0x{version:08x}")
        if current_hash != EXPECTED_CURRENT_V2_SHA256:
            raise RuntimeError(
                "current MainCode is not the exact v2 payload: " + current_hash
            )
        if len(current) != len(stock):
            raise RuntimeError("v2/stock MainCode lengths differ")
        write_slot(
            fd,
            0,
            SLOT_OFFSETS[0],
            len(current),
            PINNED_FIRMWARE_VERSION,
            stock,
        )
        os.fsync(fd)
        readback_version, readback = read_slot(fd, 0, SLOT_OFFSETS[0])
    finally:
        os.close(fd)
    readback_hash = sha256(readback)
    if readback_version != PINNED_FIRMWARE_VERSION or readback != stock:
        raise RuntimeError("physical stock MainCode slot readback mismatch")
    return {
        "slot": 0,
        "slot_offset": SLOT_OFFSETS[0],
        "slot_payload_offset": SLOT_OFFSETS[0] + SLOT_PAYLOAD_OFFSET,
        "version": f"0x{readback_version:08x}",
        "payload_bytes": len(readback),
        "previous_payload_sha256": current_hash,
        "payload_sha256": readback_hash,
        "physical_bytes_written": SLOT_PAYLOAD_OFFSET + len(readback),
        "physical_bytes_read_back": SLOT_PAYLOAD_OFFSET + len(readback),
        "highest_possible_written_offset_exclusive": (
            SLOT_OFFSETS[0] + SLOT_PAYLOAD_OFFSET + len(readback)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_l6ia", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-current-v2-slot-sha256", required=True)
    parser.add_argument("--confirm-stock-slot-sha256", required=True)
    parser.add_argument("--confirm-restore", required=True)
    args = parser.parse_args()

    if args.confirm_current_v2_slot_sha256 != EXPECTED_CURRENT_V2_SHA256:
        raise RuntimeError("current-v2-slot SHA confirmation mismatch")
    if args.confirm_stock_slot_sha256 != EXPECTED_STOCK_SHA256:
        raise RuntimeError("stock-slot SHA confirmation mismatch")
    if args.confirm_restore != CONFIRMATION:
        raise RuntimeError(f"--confirm-restore must equal {CONFIRMATION}")
    stock = load_stock_slot(args.stock_l6ia.resolve(strict=True))

    target, identity, _ = resolve_source(args.target, lsblk())
    if args.confirm_device != str(target):
        raise RuntimeError(f"--confirm-device must exactly equal {target}")
    if bool(identity.get("ro")):
        raise RuntimeError("target is read-only")
    fd = os.open(target, os.O_RDONLY | os.O_CLOEXEC)
    try:
        actual_size = device_size(fd)
    finally:
        os.close(fd)
    if actual_size != int(identity["size"]) or actual_size != EXPECTED_CARD_SIZE:
        raise RuntimeError("target is not the exact TT card size")

    result = restore_and_verify(target, stock)
    print(
        json.dumps(
            {
                "format": "line6-tt-maincode-slot0-stock-restore",
                "target": str(target),
                "identity": identity,
                "stock_l6ia": str(args.stock_l6ia.resolve()),
                "stock_l6ia_sha256": PINNED_L6IA_SHA256,
                **result,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
