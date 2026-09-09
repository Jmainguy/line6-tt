#!/usr/bin/env python3
"""Write and fully verify a *replacement* AMPLIFi microSD card.

This is intentionally separate from acquisition. It requires three exact
confirmations, refuses mounted/non-removable/non-whole-disk targets, writes the
selected image followed by zeroes to the physical end, then reads and verifies
the entire target. Never use this on the preserved original TT card.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

from acquire_microsd import CHUNK, device_size, lsblk, resolve_source


ERASE_CONFIRMATION = "ERASE-REPLACEMENT-CARD"


def hash_regular(path: Path) -> tuple[int, str]:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("source image must be a regular file")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while data := stream.read(CHUNK):
            digest.update(data)
            size += len(data)
    return size, digest.hexdigest()


def write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(fd, view)
        if count <= 0:
            raise RuntimeError("short target write")
        view = view[count:]


def write_image_and_zero_tail(source: Path, target: Path, target_size: int) -> None:
    source_size = source.stat().st_size
    if not 1_000_000_000 <= source_size <= target_size:
        raise RuntimeError(
            f"image size {source_size} is outside 1 GB..target size {target_size}"
        )
    target_fd = os.open(target, os.O_WRONLY | os.O_CLOEXEC | os.O_SYNC)
    try:
        with source.open("rb") as stream:
            written = 0
            while data := stream.read(CHUNK):
                write_all(target_fd, data)
                written += len(data)
        zero_chunk = bytes(CHUNK)
        while written < target_size:
            part = min(CHUNK, target_size - written)
            write_all(target_fd, zero_chunk[:part])
            written += part
        os.fsync(target_fd)
    finally:
        os.close(target_fd)


def verify_entire_target(source: Path, target: Path, target_size: int) -> dict:
    source_size = source.stat().st_size
    digest = hashlib.sha256()
    checked = 0
    target_fd = os.open(target, os.O_RDONLY | os.O_CLOEXEC)
    try:
        with source.open("rb") as stream:
            while data := stream.read(CHUNK):
                actual = os.read(target_fd, len(data))
                if actual != data:
                    for relative, (left, right) in enumerate(zip(data, actual)):
                        if left != right:
                            raise RuntimeError(
                                f"replacement-card mismatch at byte {checked + relative}"
                            )
                    raise RuntimeError(f"short replacement-card read at byte {checked}")
                digest.update(actual)
                checked += len(actual)
        while checked < target_size:
            length = min(CHUNK, target_size - checked)
            actual = os.read(target_fd, length)
            if len(actual) != length:
                raise RuntimeError(f"short replacement-card tail read at byte {checked}")
            if any(actual):
                first = next(index for index, value in enumerate(actual) if value)
                raise RuntimeError(f"nonzero replacement-card tail at byte {checked + first}")
            digest.update(actual)
            checked += len(actual)
    finally:
        os.close(target_fd)
    if checked != target_size or source_size > checked:
        raise RuntimeError("full replacement-card verification did not cover target")
    return {"bytes": checked, "sha256": digest.hexdigest(), "zero_tail": checked - source_size}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--confirm-device", required=True)
    parser.add_argument("--confirm-image-sha256", required=True)
    parser.add_argument("--confirm-erase", required=True)
    args = parser.parse_args()

    image = args.image.resolve(strict=True)
    image_size, image_sha256 = hash_regular(image)
    if args.confirm_image_sha256 != image_sha256:
        raise RuntimeError(
            f"image SHA confirmation mismatch: expected exact {image_sha256}"
        )
    if args.confirm_erase != ERASE_CONFIRMATION:
        raise RuntimeError(f"--confirm-erase must equal {ERASE_CONFIRMATION}")

    target, identity, _ = resolve_source(args.target, lsblk())
    if args.confirm_device != str(target):
        raise RuntimeError(f"--confirm-device must exactly equal {target}")
    if bool(identity.get("ro")):
        raise RuntimeError("replacement target is read-only")
    target_fd = os.open(target, os.O_RDONLY | os.O_CLOEXEC)
    try:
        actual_size = device_size(target_fd)
    finally:
        os.close(target_fd)
    if actual_size != int(identity["size"]):
        raise RuntimeError("replacement target size changed after inventory")
    if image_size > actual_size:
        raise RuntimeError("replacement card is smaller than selected image")

    write_image_and_zero_tail(image, target, actual_size)
    result = verify_entire_target(image, target, actual_size)
    print(
        json.dumps(
            {
                "image": str(image),
                "image_bytes": image_size,
                "image_sha256": image_sha256,
                "target": str(target),
                "identity": identity,
                **result,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
