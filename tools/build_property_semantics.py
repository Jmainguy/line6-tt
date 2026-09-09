#!/usr/bin/env python3
"""Add only executable-proven value semantics to the full TT 2.61 catalog."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import struct
import zipfile
from pathlib import Path

from firmware_catalog_symbols import extract as extract_symbols


CATALOG_SHA256 = "d28f219043200fad04a90cc35a1c0d17abfffee037128e317ee8726aea3c5111"
IMAGE0_SHA256 = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
OBSERVED_SHA256 = "3986c783eae628e1fdfd18ee9bdcca3f780b5c6ed1a08fa406a385d0b92cc2ef"
IMAGE5_SHA256 = "55ff5e7d61b51cc4583e3b847e24626e80d80ddd1fa5c9372593381ab80f9e2e"
ANDROID_APK_SHA256 = "462a9f121184be3f60548fee22b4266af011d6948de7ced6048a74aafc508f7b"
ANDROID_CLASSES_DEX_SHA256 = "897179de7ff115d6b5062caec0ec50e2707da61bc42539ae9a44d9addfb1ba62"
ANDROID_SLIDER_LIB_SHA256 = "e45f7719ee14648bd00d8267fb7cee374672a73008db5835223dab984f92e131"

NOTE_LABELS_LOW_TO_HIGH = [
    "32nd",
    "16th triplet",
    "16th",
    "dotted 16th",
    "8th triplet",
    "8th",
    "dotted 8th",
    "quarter triplet",
    "quarter",
    "dotted quarter",
    "half triplet",
    "half",
    "dotted half",
    "whole",
]


def f32(word: int) -> float:
    return struct.unpack("<f", struct.pack("<I", word))[0]


def _android_note_labels(apk: bytes) -> list[str]:
    if hashlib.sha256(apk).hexdigest() != ANDROID_APK_SHA256:
        raise ValueError("Android APK hash mismatch")
    with zipfile.ZipFile(io.BytesIO(apk)) as archive:
        classes = archive.read("classes.dex")
        slider = archive.read("lib/x86/libSlidersLogicLib.so")
    if hashlib.sha256(classes).hexdigest() != ANDROID_CLASSES_DEX_SHA256:
        raise ValueError("Android classes.dex hash mismatch")
    if hashlib.sha256(slider).hexdigest() != ANDROID_SLIDER_LIB_SHA256:
        raise ValueError("Android slider library hash mismatch")

    # The exact ELF is fixed above. Its 56 ParamLayoutDefs records begin at
    # file offset 0xc020 and are 0x38 bytes each. Layout 4 is Delay Note and
    # layout 7 is Mod Note. The app's SliderRow uses the direct note array for
    # Delay and reverses it for Mod; the opposite parameter curves make both
    # expose the same native value-to-label mapping.
    records = {}
    for index in range(56):
        words = struct.unpack_from("<14I", slider, 0xC020 + index * 0x38)
        records[words[0]] = words
    delay, mod = records[4], records[7]
    f32_at = lambda words, index: f32(words[index])
    if not (
        delay[1] == 2
        and f32_at(delay, 2) == 0.0
        and f32_at(delay, 3) == 13.0
        and delay[4:7] == (14, 12, 0)
        and f32_at(delay, 7) == 14.0
        and f32_at(delay, 8) == 1.0
        and delay[9] == 1
        and f32_at(delay, 11) == 0.0
        and f32_at(delay, 12) == 13.0
        and mod[1] == 2
        and f32_at(mod, 2) == 0.0
        and f32_at(mod, 3) == 13.0
        and mod[4:7] == (14, 11, 0)
        and f32_at(mod, 7) == 1.0
        and f32_at(mod, 8) == 14.0
        and mod[9] == 1
        and f32_at(mod, 11) == 0.0
        and f32_at(mod, 12) == 13.0
    ):
        raise ValueError("unexpected Android note-layout records")

    # Native 0 is the app-importer's explicit tempo-sync-disabled sentinel.
    # Values 1..14 run whole -> 32nd after applying either exact layout.
    return ["Off (tempo sync disabled)"] + list(reversed(NOTE_LABELS_LOW_TO_HIGH))


def _tag2_labels(prop: dict, image5: bytes, symbols, note_labels: list[str]) -> list[str] | None:
    words = prop["raw_words"]
    minimum, maximum = words[5], words[6]
    count, offset = words[0], words[1]
    if prop["name"] == "SyncSelect":
        if count != 1 or offset + 12 > len(image5):
            raise ValueError("unexpected SyncSelect presentation record")
        key, tag, value = struct.unpack_from("<III", image5, offset)
        unit_binding = (symbols.by_id(key).name, tag, symbols.by_id(value).name)
        if unit_binding == ("units", 7, "Hide"):
            return None
        if unit_binding != ("units", 7, "Note"):
            raise ValueError("unexpected SyncSelect unit binding")
        if (minimum, maximum) != (0, 14):
            raise ValueError("unexpected SyncSelect domain")
        return note_labels
    if count == 0:
        return None
    if count != maximum - minimum + 1 or offset + count * 12 > len(image5):
        raise ValueError(f"invalid tag-2 presentation table for {prop['name']}")
    labels: dict[int, str] = {}
    for index in range(count):
        label_id, tag, value_id = struct.unpack_from("<III", image5, offset + index * 12)
        if tag != 7:
            raise ValueError(f"invalid tag-2 label tag for {prop['name']}")
        value_name = symbols.by_id(value_id).name
        try:
            value = int(value_name)
        except ValueError as error:
            raise ValueError(f"non-numeric tag-2 value symbol for {prop['name']}") from error
        labels[value] = symbols.by_id(label_id).name
    expected = list(range(minimum, maximum + 1))
    if sorted(labels) != expected:
        raise ValueError(f"incomplete tag-2 label table for {prop['name']}")
    return [labels[value] for value in expected]


def semantics(prop: dict, image5: bytes, symbols, note_labels: list[str]) -> dict:
    tag = prop["value_tag"]
    words = prop["raw_words"]
    if tag == 1:
        return {
            "editor": "boolean",
            "legal_normalized_values": [0, 1],
            "stock_setter_rule": "input > 0.5 becomes 1; otherwise 0",
            "write_authorized": True,
        }
    if tag == 3:
        minimum, maximum = f32(words[5]), f32(words[6])
        if not math.isfinite(minimum) or not math.isfinite(maximum) or minimum > maximum:
            raise ValueError(f"invalid float bounds for {prop['name']}")
        return {
            "editor": "scalar-with-normalized-setter",
            "setter_input_minimum": 0.0,
            "setter_input_maximum": 1.0,
            "physical_minimum": minimum,
            "physical_maximum": maximum,
            "stock_setter_rule": "physical = minimum + (maximum - minimum) * normalized",
            "write_authorized": True,
        }
    if tag == 2:
        minimum, maximum = words[5], words[6]
        if minimum > maximum:
            raise ValueError(f"invalid integer bounds for {prop['name']}")
        labels = _tag2_labels(prop, image5, symbols, note_labels)
        preset_enum = labels is not None and prop["name"] in {
            "SyncSelect",
            "FX1MixType",
            "FX2MixType",
            "FX3MixType",
        }
        return {
            "editor": "labeled-integer" if labels is not None else "bounded-integer",
            "minimum": minimum,
            "maximum": maximum,
            "choices": list(range(minimum, maximum + 1)),
            "choice_labels": labels,
            "labels_resolved": labels is not None,
            "preset_serialization_supported": preset_enum,
            "write_authorized": preset_enum,
            "reason": (
                "firmware choice table plus hash-pinned Android note layouts; stock native preset upload path"
                if preset_enum
                else "bounded non-preset control without an authoritative presentation table"
            ),
        }
    if tag == 5:
        return {
            "editor": "internal-fixed-eq-filter-type",
            "write_authorized": False,
            "preset_serialization_supported": False,
            "reason": "all tag-5 descriptors belong only to model AUDIOBLOCK_5_Band_EQ in the GuitFixedEQ firmware group and are absent from the 100-preset corpus",
        }
    return {
        "editor": "unresolved",
        "write_authorized": False,
        "reason": "typed value domain and setter path are not yet proven",
    }


def build(
    catalog_bytes: bytes,
    image0_bytes: bytes,
    observed_bytes: bytes | None,
    image5_bytes: bytes,
    android_apk_bytes: bytes,
) -> dict:
    if hashlib.sha256(catalog_bytes).hexdigest() != CATALOG_SHA256:
        raise ValueError("full catalog hash mismatch")
    if hashlib.sha256(image0_bytes).hexdigest() != IMAGE0_SHA256:
        raise ValueError("stock image 0 hash mismatch")
    if hashlib.sha256(image5_bytes).hexdigest() != IMAGE5_SHA256:
        raise ValueError("stock image 5 hash mismatch")
    _, symbols = extract_symbols(image5_bytes)
    note_labels = _android_note_labels(android_apk_bytes)
    catalog = json.loads(catalog_bytes)
    observed = None
    if observed_bytes is not None:
        if hashlib.sha256(observed_bytes).hexdigest() != OBSERVED_SHA256:
            raise ValueError("observed schema hash mismatch")
        observed = json.loads(observed_bytes)
    models = []
    counts: dict[str, int] = {}
    for model in catalog["models"]:
        properties = []
        for prop in model["properties"]:
            enriched = dict(prop)
            enriched["semantics"] = semantics(prop, image5_bytes, symbols, note_labels)
            editor = enriched["semantics"]["editor"]
            counts[editor] = counts.get(editor, 0) + 1
            properties.append(enriched)
        enriched_model = dict(model)
        enriched_model["properties"] = properties
        models.append(enriched_model)
    observed_enum_bindings = 0
    observed_float_bindings = 0
    float_bound_exceptions = []
    if observed is not None:
        by_model = {model["name"]: model for model in models}
        for binding in observed["models"]:
            model = by_model[binding["model"]]
            by_name = {prop["name"]: prop for prop in model["properties"]}
            for prop in binding["properties"]:
                property_name = prop["state_name"].removesuffix("State")
                if binding["model"] == "Screamer" and prop["state_name"] == "State":
                    property_name = "CONTROL"
                if prop["tag"] != 2:
                    if prop["tag"] == 3:
                        descriptor = by_name[property_name]
                        domain = descriptor["semantics"]
                        observed_float_bindings += 1
                        epsilon = 1e-5
                        if not domain["physical_minimum"] - epsilon <= prop["observed_min"] <= prop["observed_max"] <= domain["physical_maximum"] + epsilon:
                            float_bound_exceptions.append({
                                "model": binding["model"],
                                "property": prop["state_name"],
                                "catalog_minimum": domain["physical_minimum"],
                                "catalog_maximum": domain["physical_maximum"],
                                "observed_minimum": prop["observed_min"],
                                "observed_maximum": prop["observed_max"],
                            })
                    continue
                descriptor = by_name[property_name]
                domain = descriptor["semantics"]
                if not domain["minimum"] <= prop["observed_min"] <= prop["observed_max"] <= domain["maximum"]:
                    raise ValueError(f"observed enum outside catalog domain for {binding['model']}")
                observed_enum_bindings += 1
    return {
        "schema": "line6-tt-property-semantics-v5",
        "source_catalog_sha256": CATALOG_SHA256,
        "source_image0_sha256": IMAGE0_SHA256,
        "source_image5_sha256": IMAGE5_SHA256,
        "source_android_apk_sha256": ANDROID_APK_SHA256,
        "models": models,
        "groups": catalog["groups"],
        "property_count": catalog["property_count"],
        "editor_counts": counts,
        "observed_schema_sha256": OBSERVED_SHA256 if observed is not None else None,
        "observed_enum_bindings_validated": observed_enum_bindings,
        "observed_float_bindings_checked": observed_float_bindings,
        "float_catalog_bound_exceptions": float_bound_exceptions,
        "proof": {
            "descriptor_projection": "stock 0x10087984 copies catalog words 2..6 into the 20-byte runtime descriptor",
            "normalized_setter": "stock 0x100879e8 clamps to 0..1, handles tags 1 and 3, and rejects other tags",
            "executable_test": "tests/test_root_normalized_setter.py",
            "tag2_choice_tables": "TT 2.61 image 5 descriptor words 0/1 and tag-7 symbol triples",
            "sync_note_layouts": "Android SliderRow note array plus libSlidersLogicLib ParamLayoutDefs 4 and 7",
            "android_classes_dex_sha256": ANDROID_CLASSES_DEX_SHA256,
            "android_slider_library_sha256": ANDROID_SLIDER_LIB_SHA256,
        },
        "policy": {
            "tag1_write_authorized": True,
            "tag3_write_authorized": True,
            "tag2_write_authorized": False,
            "tag2_preset_enum_write_authorized": True,
            "tag5_write_authorized": False,
            "word7_interpreted_as_default": False,
            "model_switch_authorized": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("catalog", type=Path)
    parser.add_argument("image0", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--observed-schema", type=Path)
    parser.add_argument("--image5", type=Path, required=True)
    parser.add_argument("--android-apk", type=Path, required=True)
    args = parser.parse_args()
    observed = args.observed_schema.read_bytes() if args.observed_schema else None
    result = build(
        args.catalog.read_bytes(),
        args.image0.read_bytes(),
        observed,
        args.image5.read_bytes(),
        args.android_apk.read_bytes(),
    )
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(f"property_count={result['property_count']}")
    print(f"editor_counts={json.dumps(result['editor_counts'], sort_keys=True)}")
    print(f"sha256={hashlib.sha256(encoded).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
