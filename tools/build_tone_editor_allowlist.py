"""Derive a closed tone-editor allowlist from the pinned stock preset corpus.

This is an offline design artifact.  It deliberately emits no transport frames and
does not authorize the state-write path.
"""
import hashlib
import json
import struct
from pathlib import Path

SCHEMA = "line6-tt-tone-editor-allowlist-v1"
CORPUS_SHA256 = "8756862dd4e39c01515516e4b00cfef8ba3c307a9d38a909ea26ce56cd847e7b"
FLOATS = {"FX1MixState", "FX2MixState", "FX3MixState", "FX4MixState",
          "ChannelVolumeState"}
BOOLS = {"VolumePostState", "FX1PostState", "FX2PostState", "FX3PostState",
         "FX4PostState", "WahEnableState", "VolumePedalEnableState",
         "PostCompEnableState", "PostEQEnableState", "FX1EnableState",
         "FX2EnableState", "FX3EnableState", "FX4EnableState",
         "GateEnableState", "CabEnableState"}
ENUMS = {"FX1MixTypeState", "FX2MixTypeState", "FX3MixTypeState"}
EXCLUDED = {
    "headphoneState": "duplicate/unknown GuitarFlow-local meaning; use proven Root Headphone control",
    "StudioModeState": "cab/output voicing semantic is not live-correlated",
}


def _u32(payload):
    if len(payload) != 8:
        raise ValueError("state payload must be exactly four bytes")
    return struct.unpack("<I", bytes.fromhex(payload))[0]


def build(raw):
    digest = hashlib.sha256(raw).hexdigest()
    if digest != CORPUS_SHA256:
        raise ValueError("expected pinned working-preset state corpus")
    source = json.loads(raw)
    if source.get("write_authorized") is not False or len(source.get("presets", [])) != 100:
        raise ValueError("unexpected preset corpus policy or size")
    found = {}
    for preset in source["presets"]:
        for obj in preset["objects"]:
            if obj.get("model") != "ToneMatchGuitarFlow":
                continue
            for prop in obj["properties"]:
                state = prop["state"]
                item = found.setdefault(state["name"], {
                    "descriptor_id": state["descriptor_id"], "tag": prop["value_tag"], "bits": set()})
                if (item["descriptor_id"], item["tag"]) != (state["descriptor_id"], prop["value_tag"]):
                    raise ValueError(f"inconsistent descriptor for {state['name']}")
                item["bits"].add(_u32(prop["payload_hex"]))
    expected = FLOATS | BOOLS | ENUMS | set(EXCLUDED)
    if set(found) != expected:
        raise ValueError("unexpected ToneMatchGuitarFlow state set")
    controls = []
    for name, item in sorted(found.items(), key=lambda pair: pair[1]["descriptor_id"]):
        bits = sorted(item["bits"])
        base = {"name": name.removesuffix("State"), "state_name": name,
                "descriptor_id": item["descriptor_id"], "tag": item["tag"]}
        if name in FLOATS:
            values = [struct.unpack("<f", struct.pack("<I", value))[0] for value in bits]
            if item["tag"] != 3 or not all(0.0 <= value <= 1.0 for value in values):
                raise ValueError(f"unsafe float domain for {name}")
            base.update(kind="normalized_float", minimum=0.0, maximum=1.0,
                        observed_min=min(values), observed_max=max(values), observed_values=len(values))
        elif name in BOOLS:
            if item["tag"] != 1 or not set(bits).issubset({0, 1}):
                raise ValueError(f"unsafe boolean domain for {name}")
            base.update(kind="boolean", allowed_values=[False, True])
        elif name in ENUMS:
            if item["tag"] != 2 or not set(bits).issubset({0, 1}):
                raise ValueError(f"unsafe enum domain for {name}")
            base.update(kind="enum", allowed_values=[0, 1])
        else:
            continue
        controls.append(base)
    return {"schema": SCHEMA, "source_sha256": digest, "preset_count": 100,
            "model": "ToneMatchGuitarFlow", "controls": controls,
            "excluded": [{"state_name": key, "reason": value} for key, value in EXCLUDED.items()],
            "transport": {"operation": 9, "object_binding": "GuitarProc runtime handle",
                          "mode_sequence_required": "unresolved; must be proven before live use"},
            "policy": {"raw_descriptor_ids_exposed": False, "arbitrary_values": False,
                       "journal_original_before_write": True, "verified_readback_required": True,
                       "reverse_order_rollback": True, "persistent_write": False,
                       "authorized_to_send": False}}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    path = root / "evidence/derived/firmware/phase6/working-preset-state-bindings.json"
    print(json.dumps(build(path.read_bytes()), indent=2))
