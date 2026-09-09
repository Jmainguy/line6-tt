#!/usr/bin/env python3
"""Package the pinned read-only image-0 bridge into a verified TT card clone."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from build_stock_card_image import (
    PINNED_FIRMWARE_VERSION,
    SLOT_OFFSETS,
    SLOT_PAYLOAD_OFFSET,
    read_slot,
    verify_equal_outside_ranges,
    write_slot,
)
from l6ia_inventory import Archive, reverse_words
from tmf_inventory import parse_chunks
import zlib


PINNED_STOCK_CARD_SHA256 = (
    "d4cb3f79f15269f85c015b2d66a343c05768893e3121e9d9329f8c25f153422b"
)
PINNED_STOCK_TMF_SHA256 = (
    "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"
)
PINNED_CUSTOM_TMF_SHA256 = (
    "c1326453b1545004873ff1c4e2d3f492444b01b88982f90dcedf941b26a8acf1"
)
EXPECTED_PATCH_OFFSET = 0x2AEC
EXPECTED_STOCK_BYTES = bytes.fromhex("012d05d124b140460b49224675f023f8")
EXPECTED_CUSTOM_BYTES = bytes.fromhex("012d05d1404662f30f01224675f023f8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def decoded_archive(tmf: bytes) -> bytes:
    chunks = [entry for entry in parse_chunks(tmf) if entry[0] == b"data"]
    if len(chunks) != 1:
        raise ValueError(f"expected one TMF data chunk, found {len(chunks)}")
    _, _, start, size = chunks[0]
    return zlib.decompress(tmf[start : start + size])


def image_payload(data: bytes, image_id: int) -> bytes:
    image = Archive.parse(data).images[image_id]
    return reverse_words(data[image.payload_offset : image.payload_offset + image.payload_length])


def validate_custom_archive(stock_data: bytes, custom_data: bytes) -> tuple[Archive, Archive]:
    stock = Archive.parse(stock_data)
    custom = Archive.parse(custom_data)
    if stock.image_count != 10 or custom.image_count != 10:
        raise ValueError("expected ten-image stock and custom archives")
    if stock_data == custom_data:
        raise ValueError("custom archive is byte-identical to stock")
    for image_id in range(1, 10):
        left = stock.images[image_id]
        right = custom.images[image_id]
        left_record = stock_data[left.record_offset : left.payload_offset + left.payload_length]
        right_record = custom_data[right.record_offset : right.payload_offset + right.payload_length]
        if left_record != right_record:
            raise ValueError(f"custom archive changes protected image {image_id}")
    stock0 = image_payload(stock_data, 0)
    custom0 = image_payload(custom_data, 0)
    if len(stock0) != len(custom0):
        raise ValueError("custom image 0 changes payload length")
    if stock0[EXPECTED_PATCH_OFFSET : EXPECTED_PATCH_OFFSET + 16] != EXPECTED_STOCK_BYTES:
        raise ValueError("stock image-0 patch window mismatch")
    if custom0[EXPECTED_PATCH_OFFSET : EXPECTED_PATCH_OFFSET + 16] != EXPECTED_CUSTOM_BYTES:
        raise ValueError("custom image-0 patch window mismatch")
    normalized = bytearray(custom0)
    # refresh_checksums() changes the primary CRC at 0x08 after the code patch.
    # The secondary CRC at 0x24 must remain unchanged because this patch is in
    # the primary region. Restore both the instruction window and that one CRC
    # field, then require the entire decoded image to equal stock.
    normalized[EXPECTED_PATCH_OFFSET : EXPECTED_PATCH_OFFSET + 16] = EXPECTED_STOCK_BYTES
    normalized[8:12] = stock0[8:12]
    if bytes(normalized) != stock0:
        differences = [
            index
            for index, pair in enumerate(zip(stock0, normalized))
            if pair[0] != pair[1]
        ]
        raise ValueError(f"unexpected decoded image-0 differences: {differences}")
    if custom0[0x24:0x28] != stock0[0x24:0x28]:
        raise ValueError("custom image-0 unexpectedly changes secondary CRC")
    return stock, custom


def build(source: Path, stock_tmf_path: Path, custom_tmf_path: Path, output: Path) -> dict[str, object]:
    for path, label in ((source, "source"), (stock_tmf_path, "stock TMF"), (custom_tmf_path, "custom TMF")):
        if not path.is_file():
            raise ValueError(f"{label} must be a regular file")
    if output.exists():
        raise ValueError("output already exists")
    source_hash = sha256_file(source)
    stock_tmf = stock_tmf_path.read_bytes()
    custom_tmf = custom_tmf_path.read_bytes()
    hashes = (source_hash, sha256_bytes(stock_tmf), sha256_bytes(custom_tmf))
    expected_hashes = (
        PINNED_STOCK_CARD_SHA256,
        PINNED_STOCK_TMF_SHA256,
        PINNED_CUSTOM_TMF_SHA256,
    )
    if hashes != expected_hashes:
        raise ValueError(f"pinned input hash mismatch: got {hashes}")
    stock_data = decoded_archive(stock_tmf)
    custom_data = decoded_archive(custom_tmf)
    stock, custom = validate_custom_archive(stock_data, custom_data)
    custom0 = image_payload(custom_data, 0)
    source_fd = os.open(source, os.O_RDONLY)
    try:
        source_version, source0 = read_slot(source_fd, 0, SLOT_OFFSETS[0])
    finally:
        os.close(source_fd)
    if source_version != PINNED_FIRMWARE_VERSION or source0 != image_payload(stock_data, 0):
        raise ValueError("source card image-0 slot is not exact pinned stock 2.61")

    try:
        with source.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst, 4 * 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        output.chmod(0o600)
        fd = os.open(output, os.O_RDWR)
        try:
            write_slot(
                fd,
                0,
                SLOT_OFFSETS[0],
                len(source0),
                PINNED_FIRMWARE_VERSION,
                custom0,
            )
            os.fsync(fd)
            version, readback = read_slot(fd, 0, SLOT_OFFSETS[0])
        finally:
            os.close(fd)
        if version != PINNED_FIRMWARE_VERSION or readback != custom0:
            raise ValueError("custom slot readback mismatch")
        end = SLOT_OFFSETS[0] + SLOT_PAYLOAD_OFFSET + max(len(source0), len(custom0))
        preserved = verify_equal_outside_ranges(source, output, [(SLOT_OFFSETS[0], end)])
        output_hash = sha256_file(output)
        output.chmod(0o400)
    except BaseException:
        output.unlink(missing_ok=True)
        raise

    return {
        "format": "line6-tt-custom-card-usb-memory-read-v1",
        "source_sha256": source_hash,
        "output_sha256": output_hash,
        "stock_tmf_sha256": hashes[1],
        "custom_tmf_sha256": hashes[2],
        "card_size": source.stat().st_size,
        "modified_card_slot": 0,
        "modified_runtime_address": "0x10002a8c",
        "decoded_patch_offset": EXPECTED_PATCH_OFFSET,
        "stock_patch_hex": EXPECTED_STOCK_BYTES.hex(),
        "custom_patch_hex": EXPECTED_CUSTOM_BYTES.hex(),
        "stock_image0_sha256": stock.images[0].decoded_sha256,
        "custom_image0_sha256": custom.images[0].decoded_sha256,
        "protected_images_1_through_9_exact": True,
        "bytes_verified_outside_slot0": preserved,
        "writes_enabled": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("stock_tmf", type=Path)
    parser.add_argument("custom_tmf", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        manifest = build(
            args.source.resolve(),
            args.stock_tmf.resolve(),
            args.custom_tmf.resolve(),
            args.output.resolve(),
        )
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps(manifest, indent=2))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
