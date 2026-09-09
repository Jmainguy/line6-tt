#!/usr/bin/env python3
"""Install or roll back the element-aware main-CPU monitor candidate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from acquire_microsd import device_size, lsblk, resolve_source
from build_custom_card_image import decoded_archive
from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot
from l6ia_inventory import Archive, reverse_words


STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
CANDIDATE_TMF = Path(
    "evidence/derived/firmware/phase3/primary-tail-candidate/"
    "ToneMatchDesktop_v2_61_00_phase3-primary-tail-monitor.tmf"
)
STOCK_TMF_SHA256 = "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"
CANDIDATE_TMF_SHA256 = "4fcb63ca8875521b9fdc1c09abbcd6edd3a821ce9849a487c872c961be7e64f3"
STOCK_HASHES = {
    0: "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e",
    2: "64464e340838ab6229b3796ef83663fd11da56a0b5c0d5a8061bfd467dfd4392",
    3: "4387711dd682f873f28486b61d843b6ab45e24e8d1de0ef01dbd9b241a35a886",
}
CANDIDATE_HASHES = {
    0: "be16e7f831f36fb1e983662056f1f97f9a3ca0f9ae774f75836c19414464903a",
    2: STOCK_HASHES[2],
    3: STOCK_HASHES[3],
}
RETIRED_ELEMENT_TAIL_HASHES = {
    0: "27d6bb1583fbd31fc663658d4d69fe625aec21f67dfbd02aa544b40d54254875",
    2: STOCK_HASHES[2],
    3: STOCK_HASHES[3],
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_images(path: Path, expected_tmf: str, expected: dict[int, str]) -> dict[int, bytes]:
    raw = path.resolve(strict=True).read_bytes()
    if sha256(raw) != expected_tmf:
        raise RuntimeError(f"TMF hash mismatch for {path}")
    archive_data = decoded_archive(raw)
    archive = Archive.parse(archive_data)
    result: dict[int, bytes] = {}
    for image_id, expected_hash in expected.items():
        image = archive.images[image_id]
        decoded = reverse_words(archive_data[image.payload_offset:image.payload_offset + image.payload_length])
        if sha256(decoded) != expected_hash:
            raise RuntimeError(f"image {image_id} hash mismatch for {path}")
        result[image_id] = decoded
    return result


def patch_slots(fd: int, expected: dict[int, str], desired: dict[int, bytes]) -> list[dict[str, object]]:
    originals: dict[int, bytes] = {}
    for image_id in (0, 2, 3):
        version, payload = read_slot(fd, image_id, SLOT_OFFSETS[image_id])
        digest = sha256(payload)
        if version != PINNED_FIRMWARE_VERSION or digest != expected[image_id]:
            raise RuntimeError(
                f"slot {image_id} preflight mismatch: version=0x{version:08x} sha256={digest}"
            )
        originals[image_id] = payload

    written: list[int] = []
    try:
        # Remove both invalid companion payloads before enabling the new main hook.
        for image_id in (2, 3, 0):
            write_slot(fd, image_id, SLOT_OFFSETS[image_id], len(originals[image_id]),
                       PINNED_FIRMWARE_VERSION, desired[image_id])
            os.fsync(fd)
            version, readback = read_slot(fd, image_id, SLOT_OFFSETS[image_id])
            if version != PINNED_FIRMWARE_VERSION or readback != desired[image_id]:
                raise RuntimeError(f"slot {image_id} physical readback mismatch")
            written.append(image_id)
    except BaseException:
        for image_id in reversed(written):
            write_slot(fd, image_id, SLOT_OFFSETS[image_id], len(desired[image_id]),
                       PINNED_FIRMWARE_VERSION, originals[image_id])
            os.fsync(fd)
            _, restored = read_slot(fd, image_id, SLOT_OFFSETS[image_id])
            if restored != originals[image_id]:
                raise RuntimeError(f"slot {image_id} automatic rollback readback failed")
        raise

    return [{
        "image_id": image_id,
        "slot_offset": SLOT_OFFSETS[image_id],
        "previous_bytes": len(originals[image_id]),
        "previous_sha256": sha256(originals[image_id]),
        "payload_bytes": len(desired[image_id]),
        "payload_sha256": sha256(desired[image_id]),
        "full_physical_readback": True,
    } for image_id in (0, 2, 3)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("install", "upgrade-element-tail", "rollback"))
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-candidate-tmf-sha256", required=True)
    args = parser.parse_args()
    if args.confirm_candidate_tmf_sha256 != CANDIDATE_TMF_SHA256:
        raise RuntimeError("candidate TMF confirmation mismatch")

    stock = load_images(STOCK_TMF, STOCK_TMF_SHA256, STOCK_HASHES)
    candidate0 = load_images(CANDIDATE_TMF, CANDIDATE_TMF_SHA256, {0: CANDIDATE_HASHES[0]})[0]
    candidate = {0: candidate0, 2: stock[2], 3: stock[3]}
    if args.mode == "install":
        expected, desired = STOCK_HASHES, candidate
    elif args.mode == "upgrade-element-tail":
        expected, desired = RETIRED_ELEMENT_TAIL_HASHES, candidate
    else:
        expected, desired = CANDIDATE_HASHES, stock

    target, identity, _ = resolve_source(args.target, lsblk())
    if args.confirm_device != str(target):
        raise RuntimeError(f"--confirm-device must exactly equal {target}")
    if bool(identity.get("ro")):
        raise RuntimeError("target is read-only")
    fd = os.open(target, os.O_RDWR | os.O_CLOEXEC | os.O_SYNC)
    try:
        if device_size(fd) != int(identity["size"]):
            raise RuntimeError("target size changed after inventory")
        slots = patch_slots(fd, expected, desired)
    finally:
        os.close(fd)
    print(json.dumps({
        "mode": args.mode,
        "target": str(target),
        "identity": identity,
        "candidate_tmf_sha256": CANDIDATE_TMF_SHA256,
        "slots": slots,
        "automatic_partial_failure_rollback": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
