#!/usr/bin/env python3
"""Reconcile observed working presets with the complete TT 2.61 model catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


OBSERVED_SHA256 = "3986c783eae628e1fdfd18ee9bdcca3f780b5c6ed1a08fa406a385d0b92cc2ef"
CATALOG_SHA256 = "d28f219043200fad04a90cc35a1c0d17abfffee037128e317ee8726aea3c5111"


def read_pinned(path: Path, digest: str) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"unexpected pinned artifact {path}")
    return json.loads(raw)


def build(observed: dict, catalog: dict) -> dict:
    if observed.get("schema") != "line6-tt-native-tone-schema-v2":
        raise ValueError("unexpected observed schema")
    if catalog.get("schema") != "line6-tt-full-model-catalog-v2":
        raise ValueError("unexpected catalog schema")
    models = catalog["models"]
    observed_indices = set()
    property_mismatches = []
    for binding in observed["models"]:
        index = binding["catalog_model_index"]
        model = models[index]
        if model["model_index"] != index or model["name"] != binding["model"]:
            raise ValueError("observed model does not match catalog index")
        observed_indices.add(index)
        catalog_properties = {prop["name"] for prop in model["properties"]}
        for prop in binding["properties"]:
            name = prop["state_name"]
            candidate = name[:-5] if name.endswith("State") else name
            if candidate not in catalog_properties:
                property_mismatches.append({
                    "model_index": index,
                    "model": model["name"],
                    "state_name": name,
                    "catalog_properties": sorted(catalog_properties),
                })
    groups = []
    for group in catalog["groups"]:
        members = set(group["members"])
        observed_members = sorted(members & observed_indices)
        missing_members = sorted(members - observed_indices)
        groups.append({
            "group_index": group["group_index"],
            "name": group["name"],
            "members": len(members),
            "observed_members": observed_members,
            "missing_members": missing_members,
            "observed_count": len(observed_members),
            "missing_count": len(missing_members),
        })
    return {
        "schema": "line6-tt-native-catalog-reconciliation-v2",
        "observed_sha256": OBSERVED_SHA256,
        "catalog_sha256": CATALOG_SHA256,
        "catalog_model_count": catalog["model_count"],
        "catalog_models_with_properties": sum(bool(model["properties"]) for model in models),
        "observed_unique_model_count": len(observed_indices),
        "unobserved_property_model_indices": sorted(
            model["model_index"] for model in models if model["properties"] and model["model_index"] not in observed_indices
        ),
        "property_name_mismatches": property_mismatches,
        "groups": groups,
        "policy": {
            "unobserved_models_authorized": False,
            "raw_descriptor_words_interpreted_as_ranges": False,
            "property_mismatch_resolved": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("observed", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(
        read_pinned(args.observed, OBSERVED_SHA256),
        read_pinned(args.catalog, CATALOG_SHA256),
    )
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(f"catalog_models={result['catalog_model_count']}")
    print(f"observed_unique_models={result['observed_unique_model_count']}")
    print(f"unobserved_property_models={len(result['unobserved_property_model_indices'])}")
    print(f"property_name_mismatches={len(result['property_name_mismatches'])}")
    print(f"sha256={hashlib.sha256(encoded).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
