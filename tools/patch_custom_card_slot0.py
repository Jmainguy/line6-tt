#!/usr/bin/env python3
"""Guardedly replace only the TT MainCode slot and verify its physical readback."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from acquire_microsd import device_size, lsblk, resolve_source
from build_custom_card_image_v2 import PINNED_CUSTOM_TMF_SHA256
from build_stock_card_image import (
    PINNED_FIRMWARE_VERSION,
    SLOT_OFFSETS,
    SLOT_PAYLOAD_OFFSET,
    read_slot,
    write_slot,
)


CONFIRMATION = "PATCH-TT-MAINCODE-SLOT0"
PINNED_V2_CARD_SHA256 = (
    "ca05d3228ff2f0c689b24455e76191334e05cbe98cddc0a07532ac990de9b0e2"
)
EXPECTED_CURRENT_V1_SHA256 = (
    "208a01969ee74856fad08db6362c19109773a4af39ca97d58ffbed723b205e6d"
)
EXPECTED_V2_SHA256 = (
    "91a01e20edcc4235b15ce2954670fc9e1dd65ff058d90629545daee719e7c531"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load_desired_slot(card_image: Path) -> bytes:
    if sha256_file(card_image) != PINNED_V2_CARD_SHA256:
        raise RuntimeError("v2 card image SHA-256 does not match the pinned artifact")
    fd = os.open(card_image, os.O_RDONLY | os.O_CLOEXEC)
    try:
        version, payload = read_slot(fd, 0, SLOT_OFFSETS[0])
    finally:
        os.close(fd)
    if version != PINNED_FIRMWARE_VERSION or sha256(payload) != EXPECTED_V2_SHA256:
        raise RuntimeError("v2 card image does not contain the pinned MainCode payload")
    return payload


def patch_and_verify(target: Path, desired: bytes) -> dict[str, object]:
    fd = os.open(target, os.O_RDWR | os.O_CLOEXEC | os.O_SYNC)
    try:
        version, current = read_slot(fd, 0, SLOT_OFFSETS[0])
        current_hash = sha256(current)
        if version != PINNED_FIRMWARE_VERSION:
            raise RuntimeError(f"current slot version is not 2.61: 0x{version:08x}")
        if current_hash != EXPECTED_CURRENT_V1_SHA256:
            raise RuntimeError(
                "current MainCode is not the fully verified v1 payload: " + current_hash
            )
        if len(current) != len(desired):
            raise RuntimeError("v1/v2 MainCode lengths differ")
        write_slot(
            fd,
            0,
            SLOT_OFFSETS[0],
            len(current),
            PINNED_FIRMWARE_VERSION,
            desired,
        )
        os.fsync(fd)
        readback_version, readback = read_slot(fd, 0, SLOT_OFFSETS[0])
    finally:
        os.close(fd)
    readback_hash = sha256(readback)
    if readback_version != PINNED_FIRMWARE_VERSION or readback != desired:
        raise RuntimeError("physical MainCode slot readback mismatch")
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
    parser.add_argument("v2_card_image", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-v2-card-sha256", required=True)
    parser.add_argument("--confirm-current-v1-slot-sha256", required=True)
    parser.add_argument("--confirm-patch", required=True)
    args = parser.parse_args()

    card_image = args.v2_card_image.resolve(strict=True)
    if args.confirm_v2_card_sha256 != PINNED_V2_CARD_SHA256:
        raise RuntimeError("v2 whole-card SHA confirmation mismatch")
    if args.confirm_current_v1_slot_sha256 != EXPECTED_CURRENT_V1_SHA256:
        raise RuntimeError("current-v1-slot SHA confirmation mismatch")
    if args.confirm_patch != CONFIRMATION:
        raise RuntimeError(f"--confirm-patch must equal {CONFIRMATION}")
    desired = load_desired_slot(card_image)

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
    if actual_size != int(identity["size"]):
        raise RuntimeError("target size changed after inventory")
    if actual_size != card_image.stat().st_size:
        raise RuntimeError("target size differs from the pinned v2 card image")

    result = patch_and_verify(target, desired)
    print(
        json.dumps(
            {
                "format": "line6-tt-maincode-slot0-patch-v2",
                "target": str(target),
                "identity": identity,
                "v2_card_image": str(card_image),
                "v2_card_sha256": PINNED_V2_CARD_SHA256,
                "custom_tmf_sha256": PINNED_CUSTOM_TMF_SHA256,
                **result,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
