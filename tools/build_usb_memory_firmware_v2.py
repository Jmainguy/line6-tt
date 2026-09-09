#!/usr/bin/env python3
"""Build the corrected two-site, read-only USB memory-bridge TMF."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from l6ia_inventory import Archive, replace_decoded_image, reverse_words
from tmf_inventory import parse_chunks, replace_uncompressed_data


ENTRY_OFFSET = 0x2A5C
COPY_OFFSET = 0x2AEC
STOCK_ENTRY = bytes.fromhex("2de9f341684680e80600")
STOCK_COPY = bytes.fromhex("012d05d124b140460b49224675f023f8")
EXPECTED_ENTRY = bytes.fromhex("2de9f64100bfaff30080")
EXPECTED_COPY = bytes.fromhex("012d05d1c2ea00414046224675f023f8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decoded_archive(tmf: bytes) -> bytes:
    chunks = [entry for entry in parse_chunks(tmf) if entry[0] == b"data"]
    if len(chunks) != 1:
        raise ValueError(f"expected one TMF data chunk, found {len(chunks)}")
    _, _, start, size = chunks[0]
    return zlib.decompress(tmf[start : start + size])


def apply_exact(data: bytes, offset: int, expected: bytes, replacement: bytes) -> bytes:
    if len(expected) != len(replacement):
        raise ValueError("same-size patch invariant failed")
    if data[offset : offset + len(expected)] != expected:
        raise ValueError(f"stock bytes do not match at offset 0x{offset:x}")
    result = bytearray(data)
    result[offset : offset + len(replacement)] = replacement
    return bytes(result)


def build(stock_tmf: bytes, entry: bytes, copy: bytes) -> tuple[bytes, dict[str, object]]:
    if entry != EXPECTED_ENTRY:
        raise ValueError(f"unexpected entry patch: {entry.hex()}")
    if copy != EXPECTED_COPY:
        raise ValueError(f"unexpected copy patch: {copy.hex()}")
    stock_archive_data = decoded_archive(stock_tmf)
    stock_archive = Archive.parse(stock_archive_data)
    stock_image = stock_archive.images[0]
    wire = stock_archive_data[
        stock_image.payload_offset : stock_image.payload_offset + stock_image.payload_length
    ]
    stock_image0 = reverse_words(wire)
    image0 = apply_exact(stock_image0, ENTRY_OFFSET, STOCK_ENTRY, entry)
    image0 = apply_exact(image0, COPY_OFFSET, STOCK_COPY, copy)
    image0 = refresh_checksums(image0)
    validate_image(image0)

    patched_archive_data = replace_decoded_image(stock_archive_data, 0, image0)
    patched_tmf = replace_uncompressed_data(stock_tmf, patched_archive_data)
    patched_archive = Archive.parse(decoded_archive(patched_tmf))
    for image_id in range(1, stock_archive.image_count):
        before = stock_archive.images[image_id]
        after = patched_archive.images[image_id]
        before_record = stock_archive_data[
            before.record_offset : before.payload_offset + before.payload_length
        ]
        after_record = patched_archive_data[
            after.record_offset : after.payload_offset + after.payload_length
        ]
        if before_record != after_record:
            raise ValueError(f"protected image {image_id} changed")

    manifest: dict[str, object] = {
        "format": "line6-tt-usb-memory-read-v2",
        "stock_tmf_sha256": sha256(stock_tmf),
        "patched_tmf_sha256": sha256(patched_tmf),
        "stock_size": len(stock_tmf),
        "patched_size": len(patched_tmf),
        "writes_enabled": False,
        "address_encoding": "(wValue << 16) | wIndex",
        "patches": [
            {
                "purpose": "preserve wValue while retaining the stock stack layout",
                "decoded_offset": ENTRY_OFFSET,
                "runtime_address": "0x100029fc",
                "old_hex": STOCK_ENTRY.hex(),
                "new_hex": entry.hex(),
            },
            {
                "purpose": "construct source address and copy bounded response",
                "decoded_offset": COPY_OFFSET,
                "runtime_address": "0x10002a8c",
                "old_hex": STOCK_COPY.hex(),
                "new_hex": copy.hex(),
            },
        ],
        "stock_image0_sha256": sha256(stock_image0),
        "patched_image0_sha256": sha256(image0),
        "protected_images_1_through_9_exact": True,
    }
    return patched_tmf, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("entry", type=Path)
    parser.add_argument("copy", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    patched, manifest = build(
        args.stock.read_bytes(), args.entry.read_bytes(), args.copy.read_bytes()
    )
    args.output.write_bytes(patched)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
