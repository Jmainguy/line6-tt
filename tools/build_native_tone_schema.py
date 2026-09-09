#!/usr/bin/env python3
"""Build a hash-pinned inventory of every native model/property in 100 presets."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
from collections import defaultdict
from pathlib import Path


SOURCE_SHA256 = "8756862dd4e39c01515516e4b00cfef8ba3c307a9d38a909ea26ce56cd847e7b"


def decode_value(tag: int, payload_hex: str):
    raw = bytes.fromhex(payload_hex)
    if len(raw) != 4:
        raise ValueError("native state is not four bytes")
    bits = struct.unpack("<I", raw)[0]
    if tag == 3:
        value = struct.unpack("<f", raw)[0]
        if not math.isfinite(value):
            raise ValueError("native float is not finite")
        return bits, value
    if tag in (1, 2, 7):
        return bits, bits
    raise ValueError(f"unsupported native state tag {tag}")


def build(raw: bytes) -> dict:
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError("unexpected working-preset binding corpus")
    source = json.loads(raw)
    presets = source.get("presets")
    if source.get("write_authorized") is not False or not isinstance(presets, list) or len(presets) != 100:
        raise ValueError("unexpected corpus policy or preset count")
    collected = defaultdict(lambda: {"presets": set(), "bits": set(), "values": []})
    model_occurrences = defaultdict(set)
    for preset_index, preset in enumerate(presets):
        for obj in preset["objects"]:
            path = tuple(obj["path"])
            model = obj.get("model")
            model_index = obj.get("catalog_model_index")
            if model is None:
                if obj.get("properties"):
                    raise ValueError("properties without a resolved model")
                continue
            model_occurrences[(path, model, model_index)].add(preset_index)
            for prop in obj["properties"]:
                state = prop["state"]
                key = (path, model, model_index, state["name"], state["descriptor_id"], prop["value_tag"])
                bits, value = decode_value(prop["value_tag"], prop["payload_hex"])
                item = collected[key]
                item["presets"].add(preset_index)
                item["bits"].add(bits)
                item["values"].append(value)
    model_properties = defaultdict(list)
    for (path, model, model_index, state_name, descriptor_id, tag), values in collected.items():
        observed = sorted(set(values["values"]))
        item = {
            "state_name": state_name,
            "descriptor_id": descriptor_id,
            "tag": tag,
            "preset_occurrences": len(values["presets"]),
            "observed_distinct_values": len(values["bits"]),
            "observed_min": observed[0],
            "observed_max": observed[-1],
        }
        model_properties[(path, model, model_index)].append(item)
    output = []
    for (path, model, model_index), occurrences in sorted(model_occurrences.items()):
        output.append({
            "object_path": list(path),
            "model": model,
            "catalog_model_index": model_index,
            "preset_occurrences": len(occurrences),
            "properties": sorted(model_properties[(path, model, model_index)], key=lambda item: (item["descriptor_id"], item["state_name"])),
        })
    return {
        "schema": "line6-tt-native-tone-schema-v2",
        "source_sha256": SOURCE_SHA256,
        "preset_count": 100,
        "model_bindings": len(output),
        "property_bindings": sum(len(model["properties"]) for model in output),
        "models": output,
        "policy": {
            "observed_ranges_are_write_ranges": False,
            "model_switch_authorized": False,
            "property_insert_remove_authorized": False,
            "persistent_write_authorized": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.source.read_bytes())
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(f"native_tone_schema={args.output}")
    print(f"model_bindings={result['model_bindings']}")
    print(f"property_bindings={result['property_bindings']}")
    print(f"sha256={hashlib.sha256(encoded).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
