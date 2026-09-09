#!/usr/bin/env python3
"""Inventory exact audio-rate-family constants in the pinned stock SHARC image."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

from analyze_firmware_corpus import sharc_boot_stream
from sharc_transport_markers import decode_selected, unpack_l48


STOCK_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
CONSTANTS = (44100, 48000, 88200, 96000, 176400, 192000,
             11289600, 12288000, 22579200, 24576000)


def inventory(image):
    digest = hashlib.sha256(image).hexdigest()
    if digest != STOCK_SHA256:
        raise ValueError("expected exact stock SHARC image 4")
    hits = {value: [] for value in CONSTANTS}
    for stream in sharc_boot_stream(image)["streams"]:
        for block in stream["blocks"]:
            start = block["header_offset"] + 12
            if block["name"] == "INIT_L48":
                words = unpack_l48(
                    image[start:start + block["stored_payload_bytes"]],
                    block["word_count"],
                )
                for index, word in enumerate(words):
                    decoded = decode_selected(word, block["target"] + index)
                    immediate = decoded.get("immediate")
                    if immediate in hits:
                        hits[immediate].append({
                            "space": "PM immediate",
                            "address": block["target"] + index,
                            "word": decoded["word"],
                        })
            elif block["name"] == "INIT_L32":
                raw = image[start:start + block["payload_bytes"]]
                words = struct.unpack(f">{block['word_count']}I", raw)
                for index, word in enumerate(words):
                    if word in hits:
                        hits[word].append({
                            "space": "DM word", "address": block["target"] + index
                        })
    return {
        "format": "amplifi-tt-sharc-clock-family-inventory-v1",
        "image_sha256": digest,
        "hits": {str(value): entries for value, entries in hits.items()},
        "present": [value for value in CONSTANTS if hits[value]],
        "absent": [value for value in CONSTANTS if not hits[value]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.image.read_bytes()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
