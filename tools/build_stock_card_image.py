#!/usr/bin/env python3
"""Build a stock AMPLIFi card image from a verified clone and L6IA archive.

The source must be a regular-file acquisition, never a block device. The
original acquisition is opened read-only and the output must not already exist.
Only the six UUE-managed image slots (0..5) are changed.
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import sys
import zlib

from l6ia_inventory import Archive, reverse_words


SLOT_MAGIC = 0x56112603
SLOT_PAYLOAD_OFFSET = 0x200
PINNED_L6IA_SHA256 = "1466963c63840c88d9cd38a53c268bf191704c48dec97d5ae998aa46d02f85cd"
PINNED_FIRMWARE_VERSION = 0x02610000
MIB = 1024 * 1024
SLOT_OFFSETS = {
    0: 128 * MIB,
    1: 132 * MIB,
    2: 136 * MIB,
    3: 140 * MIB,
    4: 82 * MIB,
    5: 0,
}


def pread_exact(fd: int, length: int, offset: int) -> bytes:
    data = os.pread(fd, length, offset)
    if len(data) != length:
        raise ValueError(
            f"short read at 0x{offset:x}: expected {length}, received {len(data)}"
        )
    return data


def read_slot(fd: int, image_id: int, offset: int) -> tuple[int, bytes]:
    header = pread_exact(fd, 16, offset)
    magic, version, stored_crc, size = struct.unpack("<4I", header)
    if magic != SLOT_MAGIC:
        raise ValueError(
            f"image {image_id} slot 0x{offset:x}: bad magic 0x{magic:08x}"
        )
    if not 0 < size < 4 * MIB:
        raise ValueError(f"image {image_id} slot 0x{offset:x}: invalid size {size}")
    reserved = pread_exact(fd, SLOT_PAYLOAD_OFFSET - 16, offset + 16)
    if any(reserved):
        raise ValueError(f"image {image_id} slot 0x{offset:x}: reserved area is not zero")
    payload = pread_exact(fd, size, offset + SLOT_PAYLOAD_OFFSET)
    calculated_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if calculated_crc != stored_crc:
        raise ValueError(
            f"image {image_id} slot 0x{offset:x}: CRC mismatch "
            f"stored=0x{stored_crc:08x} calculated=0x{calculated_crc:08x}"
        )
    return version, payload


def write_slot(
    fd: int,
    image_id: int,
    offset: int,
    old_size: int,
    firmware_version: int,
    payload: bytes,
) -> None:
    if not payload or len(payload) >= 4 * MIB:
        raise ValueError(f"image {image_id}: invalid replacement size {len(payload)}")
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    header = struct.pack("<4I", SLOT_MAGIC, firmware_version, crc, len(payload))
    os.pwrite(fd, header, offset)
    os.pwrite(fd, bytes(SLOT_PAYLOAD_OFFSET - 16), offset + 16)
    clear_size = max(old_size, len(payload))
    chunk = bytes(1024 * 1024)
    cleared = 0
    while cleared < clear_size:
        part = min(len(chunk), clear_size - cleared)
        os.pwrite(fd, chunk[:part], offset + SLOT_PAYLOAD_OFFSET + cleared)
        cleared += part
    os.pwrite(fd, payload, offset + SLOT_PAYLOAD_OFFSET)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(4 * MIB):
            digest.update(chunk)
    return digest.hexdigest()


def verify_equal_outside_ranges(
    source: Path, output: Path, allowed_ranges: list[tuple[int, int]]
) -> int:
    """Require identical files except within sorted half-open byte ranges."""
    source_size = source.stat().st_size
    if output.stat().st_size != source_size:
        raise ValueError("output size differs from source")
    normalized: list[tuple[int, int]] = []
    for start, end in sorted(allowed_ranges):
        if not 0 <= start <= end <= source_size:
            raise ValueError(f"invalid allowed mutation range 0x{start:x}..0x{end:x}")
        if normalized and start < normalized[-1][1]:
            raise ValueError("allowed mutation ranges overlap")
        normalized.append((start, end))

    source_fd = os.open(source, os.O_RDONLY)
    output_fd = os.open(output, os.O_RDONLY)
    checked = 0
    try:
        cursor = 0
        for start, end in normalized + [(source_size, source_size)]:
            while cursor < start:
                length = min(4 * MIB, start - cursor)
                before = pread_exact(source_fd, length, cursor)
                after = pread_exact(output_fd, length, cursor)
                if before != after:
                    for relative, (left, right) in enumerate(zip(before, after)):
                        if left != right:
                            raise ValueError(
                                "unexpected mutation outside slots at "
                                f"0x{cursor + relative:x}"
                            )
                    raise ValueError("unexpected mutation outside slots")
                checked += length
                cursor += length
            cursor = end
    finally:
        os.close(source_fd)
        os.close(output_fd)
    return checked


def build(source: Path, archive_path: Path, output: Path) -> None:
    if not source.is_file():
        raise ValueError("source must be a regular-file card acquisition")
    if not archive_path.is_file():
        raise ValueError("L6IA archive must be a regular file")
    if output.exists():
        raise ValueError("output already exists")

    archive_data = archive_path.read_bytes()
    archive_sha256 = hashlib.sha256(archive_data).hexdigest()
    if archive_sha256 != PINNED_L6IA_SHA256:
        raise ValueError(
            "L6IA archive is not pinned stock 2.61: "
            f"expected {PINNED_L6IA_SHA256}, got {archive_sha256}"
        )
    archive = Archive.parse(archive_data)
    if len(archive.images) < 6:
        raise ValueError("L6IA archive does not contain images 0..5")
    versions = {archive.images[i].firmware_version for i in range(6)}
    if len(versions) != 1:
        raise ValueError("images 0..5 do not share one firmware version")
    firmware_version = versions.pop()
    if firmware_version != PINNED_FIRMWARE_VERSION:
        raise ValueError(
            f"unexpected pinned firmware version 0x{firmware_version:08x}"
        )

    old_sizes: dict[int, int] = {}
    source_fd = os.open(source, os.O_RDONLY)
    try:
        for image_id, offset in SLOT_OFFSETS.items():
            _, payload = read_slot(source_fd, image_id, offset)
            old_sizes[image_id] = len(payload)
    finally:
        os.close(source_fd)

    try:
        with source.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst, 4 * MIB)
            dst.flush()
            os.fsync(dst.fileno())
        output.chmod(0o600)

        output_fd = os.open(output, os.O_RDWR)
        try:
            for image_id, offset in SLOT_OFFSETS.items():
                image = archive.images[image_id]
                encoded = archive_data[
                    image.payload_offset : image.payload_offset + image.payload_length
                ]
                payload = reverse_words(encoded)
                write_slot(
                    output_fd,
                    image_id,
                    offset,
                    old_sizes[image_id],
                    firmware_version,
                    payload,
                )
            os.fsync(output_fd)
            for image_id, offset in SLOT_OFFSETS.items():
                version, payload = read_slot(output_fd, image_id, offset)
                if version != firmware_version:
                    raise ValueError(f"image {image_id}: version readback mismatch")
                expected = archive.images[image_id]
                encoded = archive_data[
                    expected.payload_offset : expected.payload_offset
                    + expected.payload_length
                ]
                if payload != reverse_words(encoded):
                    raise ValueError(f"image {image_id}: payload readback mismatch")
        finally:
            os.close(output_fd)
        allowed_ranges = [
            (
                SLOT_OFFSETS[image_id],
                SLOT_OFFSETS[image_id]
                + SLOT_PAYLOAD_OFFSET
                + max(old_sizes[image_id], archive.images[image_id].payload_length),
            )
            for image_id in range(6)
        ]
        preserved_bytes = verify_equal_outside_ranges(source, output, allowed_ranges)
        output.chmod(0o400)
    except BaseException:
        output.unlink(missing_ok=True)
        raise

    print(f"source_sha256={sha256_file(source)}")
    print(f"output_sha256={sha256_file(output)}")
    print(f"firmware_version=0x{firmware_version:08x}")
    print(f"pinned_l6ia_sha256={archive_sha256}")
    print(f"preserved_bytes_verified={preserved_bytes}")
    for image_id in range(6):
        image = archive.images[image_id]
        print(
            f"image={image_id} slot=0x{SLOT_OFFSETS[image_id]:08x} "
            f"old_size={old_sizes[image_id]} new_size={image.payload_length} "
            f"crc32=0x{image.stored_crc32:08x}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("l6ia", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        build(args.source.resolve(), args.l6ia.resolve(), args.output.resolve())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
