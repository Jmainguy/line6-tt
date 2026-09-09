#!/usr/bin/env python3
"""Build the same-size, read-only USB memory-bridge TMF and a diff manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from l6ia_inventory import Archive, replace_decoded_image
from tmf_inventory import parse_chunks, replace_uncompressed_data


IMAGE0_OFFSET = 0x2AEC
STOCK_IMAGE0 = bytes.fromhex("012d05d124b140460b49224675f023f8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decoded_archive(tmf: bytes) -> bytes:
    for tag, _, start, size in parse_chunks(tmf):
        if tag == b"data":
            return zlib.decompress(tmf[start : start + size])
    raise ValueError("TMF data chunk missing")


def apply_exact(data: bytes, offset: int, expected: bytes, replacement: bytes) -> bytes:
    if len(expected) != len(replacement):
        raise ValueError("same-size patch invariant failed")
    if data[offset : offset + len(expected)] != expected:
        raise ValueError(f"stock bytes do not match at offset 0x{offset:x}")
    result = bytearray(data)
    result[offset : offset + len(replacement)] = replacement
    return bytes(result)


def build(stock_tmf: bytes, trampoline: bytes) -> tuple[bytes, dict[str, object]]:
    if len(trampoline) != 16:
        raise ValueError("trampoline must be exactly 16 bytes")
    archive_data = decoded_archive(stock_tmf)
    archive = Archive.parse(archive_data)
    image = archive.images[0]
    wire = archive_data[image.payload_offset : image.payload_offset + image.payload_length]
    from l6ia_inventory import reverse_words

    image0 = apply_exact(reverse_words(wire), IMAGE0_OFFSET, STOCK_IMAGE0, trampoline)
    image0 = refresh_checksums(image0)
    validate_image(image0)

    patched_archive = replace_decoded_image(archive_data, 0, image0)
    patched_tmf = replace_uncompressed_data(stock_tmf, patched_archive)

    reparsed = Archive.parse(decoded_archive(patched_tmf))
    manifest: dict[str, object] = {
        "format": "line6-tt-usb-memory-read-v1",
        "stock_tmf_sha256": sha256(stock_tmf),
        "patched_tmf_sha256": sha256(patched_tmf),
        "stock_size": len(stock_tmf),
        "patched_size": len(patched_tmf),
        "writes_enabled": False,
        "patches": [
            {
                "image_id": 0,
                "decoded_offset": IMAGE0_OFFSET,
                "runtime_address": "0x10002a8c",
                "old_hex": STOCK_IMAGE0.hex(),
                "new_hex": trampoline.hex(),
            },
        ],
        "images": {
            str(image_id): {
                "archive_crc32": f"0x{reparsed.images[image_id].stored_crc32:08x}",
                "decoded_sha256": reparsed.images[image_id].decoded_sha256,
            }
            for image_id in (0,)
        },
    }
    return patched_tmf, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("trampoline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    patched, manifest = build(args.stock.read_bytes(), args.trampoline.read_bytes())
    args.output.write_bytes(patched)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
