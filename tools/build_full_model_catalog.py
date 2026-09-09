#!/usr/bin/env python3
"""Inventory every model/property descriptor in pinned TT 2.61 image 5."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
from pathlib import Path

from firmware_catalog_symbols import IMAGE_SHA, extract


def build(image: bytes) -> dict:
    _, symbols = extract(image)
    model_base, model_count = struct.unpack_from("<II", image, 24)
    if model_count != 351 or model_base + model_count * 56 > len(image):
        raise ValueError("unexpected TT model table geometry")
    models = []
    property_total = 0
    for model_index in range(model_count):
        offset = model_base + model_index * 56
        words = struct.unpack_from("<14I", image, offset)
        prop_count, prop_base = words[7], words[11]
        output_count, output_base = words[8], words[12]
        if prop_base + prop_count * 32 > len(image) or output_base + output_count * 28 > len(image):
            raise ValueError(f"model {model_index} descriptor extent exceeds image")
        properties = []
        for ordinal in range(prop_count):
            prop_offset = prop_base + ordinal * 32
            raw = struct.unpack_from("<8I", image, prop_offset)
            properties.append({
                "ordinal": ordinal,
                "file_offset": prop_offset,
                "name": symbols.by_id(raw[2]).name,
                "symbol_id": raw[2],
                "value_tag": raw[3] & 0xFF,
                "wire_property_id": raw[4],
                "raw_words": list(raw),
            })
        outputs = []
        for ordinal in range(output_count):
            output_offset = output_base + ordinal * 28
            raw = struct.unpack_from("<7I", image, output_offset)
            outputs.append({
                "ordinal": ordinal,
                "file_offset": output_offset,
                "name": symbols.by_id(raw[2]).name,
                "symbol_id": raw[2],
                "raw_words": list(raw),
            })
        property_total += len(properties)
        models.append({
            "model_index": model_index,
            "file_offset": offset,
            "name": symbols.by_id(words[2]).name,
            "symbol_id": words[2],
            "raw_words": list(words),
            "properties": properties,
            "outputs": outputs,
        })
    group_base, group_count = struct.unpack_from("<II", image, 32)
    if group_base + group_count * 32 > len(image):
        raise ValueError("model group table exceeds image")
    groups = []
    for group_index in range(group_count):
        offset = group_base + group_index * 32
        words = struct.unpack_from("<8I", image, offset)
        member_count, member_base = words[5], words[6]
        if member_base + member_count * 4 > len(image):
            raise ValueError(f"model group {group_index} members exceed image")
        members = list(struct.unpack_from(f"<{member_count}I", image, member_base)) if member_count else []
        if any(member >= model_count for member in members):
            raise ValueError(f"model group {group_index} contains invalid model")
        groups.append({
            "group_index": group_index,
            "file_offset": offset,
            "name": symbols.by_id(words[2]).name,
            "symbol_id": words[2],
            "raw_words": list(words),
            "members": members,
        })
    return {
        "schema": "line6-tt-full-model-catalog-v2",
        "image5_sha256": IMAGE_SHA,
        "model_count": model_count,
        "property_count": property_total,
        "group_count": group_count,
        "models": models,
        "groups": groups,
        "policy": {
            "raw_descriptor_words_interpreted_as_ranges": False,
            "model_switch_authorized": False,
            "property_write_authorized": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.image.read_bytes())
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(f"model_count={result['model_count']}")
    print(f"property_count={result['property_count']}")
    print(f"sha256={hashlib.sha256(encoded).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
