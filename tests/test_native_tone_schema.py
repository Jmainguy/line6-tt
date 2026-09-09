import hashlib
import json
from pathlib import Path

import pytest

from build_native_tone_schema import SOURCE_SHA256, build


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "evidence/derived/firmware/phase6/working-preset-state-bindings.json"


def test_complete_pinned_native_schema():
    raw = SOURCE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SOURCE_SHA256
    result = build(raw)
    assert result["preset_count"] == 100
    assert result["model_bindings"] == len(result["models"])
    assert result["property_bindings"] == sum(len(model["properties"]) for model in result["models"])
    assert result["model_bindings"] > 100
    assert result["property_bindings"] > 300
    amp = next(model for model in result["models"] if model["object_path"] == ["GuitarProc", "Amp"] and model["model"] == "BritGainJ800")
    drive = next(prop for prop in amp["properties"] if prop["state_name"] == "DriveState")
    assert drive["tag"] == 3
    assert 0.0 <= drive["observed_min"] <= drive["observed_max"] <= 1.0
    assert result["policy"]["persistent_write_authorized"] is False


def test_schema_rejects_unpinned_or_nonfinite_input():
    raw = bytearray(SOURCE.read_bytes())
    raw[-2] ^= 1
    with pytest.raises(ValueError, match="unexpected working-preset"):
        build(bytes(raw))

    source = json.loads(SOURCE.read_text())
    source["write_authorized"] = True
    encoded = json.dumps(source).encode()
    with pytest.raises(ValueError, match="unexpected working-preset"):
        build(encoded)
