#!/usr/bin/env python3
"""Build a same-size TMF routing USB request 0x68 to the editor RPC handler."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from l6ia_inventory import Archive, replace_decoded_image
from tmf_inventory import parse_chunks, replace_uncompressed_data


# Primary runtime 0x10017544 corresponds to decoded image offset +0x60.
IMAGE0_OFFSET = 0x175A4
STOCK_TARGET = bytes.fromhex("ed0d0114")  # Thumb target 0x14010dec + 1
EDITOR_TARGET = bytes.fromhex("dd090114")  # Thumb target 0x140109dc + 1


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decoded_archive(tmf: bytes) -> bytes:
    for tag, _, start, size in parse_chunks(tmf):
        if tag == b"data":
            return zlib.decompress(tmf[start : start + size])
    raise ValueError("TMF data chunk missing")


def build(stock_tmf: bytes) -> tuple[bytes, dict[str, object]]:
    archive_data = decoded_archive(stock_tmf)
    archive = Archive.parse(archive_data)
    image = archive.images[0]
    wire = archive_data[image.payload_offset : image.payload_offset + image.payload_length]
    from l6ia_inventory import reverse_words

    image0 = bytearray(reverse_words(wire))
    if image0[IMAGE0_OFFSET : IMAGE0_OFFSET + 4] != STOCK_TARGET:
        raise ValueError("stock updater-handler thunk target does not match")
    image0[IMAGE0_OFFSET : IMAGE0_OFFSET + 4] = EDITOR_TARGET
    image0 = bytearray(refresh_checksums(bytes(image0)))
    validate_image(bytes(image0))

    patched_archive = replace_decoded_image(archive_data, 0, bytes(image0))
    patched_tmf = replace_uncompressed_data(stock_tmf, patched_archive)
    manifest: dict[str, object] = {
        "format": "line6-tt-usb-editor-route-v1",
        "stock_tmf_sha256": sha256(stock_tmf),
        "patched_tmf_sha256": sha256(patched_tmf),
        "stock_size": len(stock_tmf),
        "patched_size": len(patched_tmf),
        "patches": [{
            "image_id": 0,
            "decoded_offset": IMAGE0_OFFSET,
            "runtime_address": "0x10017544",
            "old_target": "0x14010ded",
            "new_target": "0x140109dd",
            "old_hex": STOCK_TARGET.hex(),
            "new_hex": EDITOR_TARGET.hex(),
        }],
        "recovery_image_modified": False,
        "audio_or_dsp_code_modified": False,
    }
    return patched_tmf, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    patched, manifest = build(args.stock.read_bytes())
    args.output.write_bytes(patched)
    args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
