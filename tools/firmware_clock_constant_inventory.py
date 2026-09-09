#!/usr/bin/env python3
"""Inventory aligned clock/rate constants across the pinned TT 2.61 corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path


CONSTANTS = (44100, 48000, 88200, 96000, 176400, 192000,
             11289600, 12288000, 22579200, 24576000)
EXPECTED_SHA256 = {
    0: "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e",
    1: "a839fd5f3617a11827ae87bc6ae0dea4ec7ae400f10e4688afaedc2ff5d00fb7",
    2: "64464e340838ab6229b3796ef83663fd11da56a0b5c0d5a8061bfd467dfd4392",
    3: "4387711dd682f873f28486b61d843b6ab45e24e8d1de0ef01dbd9b241a35a886",
    4: "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b",
    5: "55ff5e7d61b51cc4583e3b847e24626e80d80ddd1fa5c9372593381ab80f9e2e",
    6: "af1d19338c4e25ba2df7d3336b70eb354c889865329c10dba1816f20401008ef",
    7: "7029b63a91b39d1aac75343b8c0a4ed344fe69454ee7a885de1eaef353d4710b",
    8: "1fe793254dd732b1e77064eb2d5cb81da9b04f940c9b9f8518e35a5ef9929858",
    9: "51b91ef71bec9410492d2aeba9fd4bb3af858938987476c5369cbce0de6b6c79",
}


def inventory(directory: Path) -> dict[str, object]:
    images = []
    aggregate = {value: [] for value in CONSTANTS}
    for image_id, expected in EXPECTED_SHA256.items():
        path = directory / f"image-{image_id:02d}-decoded.bin"
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            raise ValueError(f"image {image_id} SHA-256 mismatch")
        image_hits = {value: [] for value in CONSTANTS}
        # These decoded containers all begin on a 32-bit boundary. This scope
        # intentionally excludes byte-unaligned coincidences between words.
        for offset in range(0, len(data) - 3, 4):
            word = data[offset:offset + 4]
            for endian, label in ((">", "big"), ("<", "little")):
                value = struct.unpack(f"{endian}I", word)[0]
                if value in image_hits:
                    hit = {"file_offset": offset, "byte_order": label}
                    image_hits[value].append(hit)
                    aggregate[value].append({"image_id": image_id, **hit})
        images.append({
            "image_id": image_id,
            "sha256": digest,
            "hits": {str(value): entries for value, entries in image_hits.items() if entries},
        })
    return {
        "format": "amplifi-tt-261-corpus-clock-constant-inventory-v1",
        "scope": "32-bit-aligned words in all ten exact decoded 2.61 images, both byte orders",
        "limitations": [
            "does not decode packed SHARC L48 instruction immediates",
            "does not exclude computed, split, compressed, encrypted, or byte-unaligned constants",
            "constant absence does not prove hardware clock-family absence",
        ],
        "images": images,
        "present": {str(value): entries for value, entries in aggregate.items() if entries},
        "absent": [value for value, entries in aggregate.items() if not entries],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(inventory(args.directory), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
