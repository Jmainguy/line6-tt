#!/usr/bin/env python3
"""Install the pinned slot-bridge candidate into MainCode slot 0 only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

from acquire_microsd import device_size, lsblk, resolve_source
from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot

CANDIDATE = Path("evidence/derived/firmware/phase6/slot-bridge-candidate/image-00-decoded.bin")
CANDIDATE_SHA = "ad86dc8f2c89c84f0b64493a29f8c0128afa1b855dc5238d0e73ff15eb820a87"
CURRENT_SHA = "be16e7f831f36fb1e983662056f1f97f9a3ca0f9ae774f75836c19414464903a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-candidate-sha256", required=True)
    args = parser.parse_args()
    if args.confirm_candidate_sha256 != CANDIDATE_SHA:
        raise RuntimeError("candidate confirmation mismatch")
    desired = CANDIDATE.resolve(strict=True).read_bytes()
    if sha(desired) != CANDIDATE_SHA:
        raise RuntimeError("candidate artifact hash mismatch")
    target, identity, _ = resolve_source(args.target, lsblk())
    if args.confirm_device != str(target) or bool(identity.get("ro")):
        raise RuntimeError("target confirmation mismatch or device is read-only")
    fd = os.open(target, os.O_RDWR | os.O_CLOEXEC | os.O_SYNC)
    try:
        if device_size(fd) != int(identity["size"]):
            raise RuntimeError("target size changed after inventory")
        version, current = read_slot(fd, 0, SLOT_OFFSETS[0])
        if version != PINNED_FIRMWARE_VERSION or sha(current) != CURRENT_SHA:
            raise RuntimeError(
                f"MainCode preflight mismatch version=0x{version:08x} sha256={sha(current)}"
            )
        write_slot(fd, 0, SLOT_OFFSETS[0], len(current), PINNED_FIRMWARE_VERSION, desired)
        os.fsync(fd)
        read_version, readback = read_slot(fd, 0, SLOT_OFFSETS[0])
        if read_version != PINNED_FIRMWARE_VERSION or readback != desired:
            write_slot(fd, 0, SLOT_OFFSETS[0], len(desired), version, current)
            os.fsync(fd)
            _, restored = read_slot(fd, 0, SLOT_OFFSETS[0])
            if restored != current:
                raise RuntimeError("candidate readback and automatic rollback both failed")
            raise RuntimeError("candidate physical readback failed; old MainCode restored")
    finally:
        os.close(fd)
    print(json.dumps({
        "target": str(target),
        "identity": identity,
        "previous_sha256": CURRENT_SHA,
        "candidate_sha256": CANDIDATE_SHA,
        "candidate_bytes": len(desired),
        "full_physical_readback": True,
        "changed_slots": [0],
        "protected_slots": [1, 2, 3, 4, 5],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
