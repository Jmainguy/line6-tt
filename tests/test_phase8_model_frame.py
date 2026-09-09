import hashlib
import importlib.util
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "model_frame", ROOT / "tools/build_phase8_model_frame.py")
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)
IMAGE = ROOT / "evidence/derived/l6ia/image-06-decoded.bin"


def test_exact_no_amp_frame():
    frame = MODEL.build(IMAGE.read_bytes(), 0x80000001, 0x00315030)
    assert len(frame) == 408
    assert struct.unpack_from("<III", frame) == (0x03000064, 0x80000001, 0x00315030)
    assert hashlib.sha256(frame[12:]).hexdigest() == MODEL.PAYLOAD_SHA
    assert frame[12:] == IMAGE.read_bytes()[0xA6850:0xA69DC]


@pytest.mark.parametrize("request_id", [0, 1, 0x7FFFFFFF, 0xFFFFFFFF])
def test_rejects_nonowned_ids(request_id):
    with pytest.raises(ValueError):
        MODEL.build(IMAGE.read_bytes(), request_id, 0x00315030)


@pytest.mark.parametrize("handle", [0, 0xFFFFFFFF])
def test_rejects_invalid_handle(handle):
    with pytest.raises(ValueError):
        MODEL.build(IMAGE.read_bytes(), 0x80000001, handle)


def test_rejects_unpinned_bundle():
    image = bytearray(IMAGE.read_bytes())
    image[0] ^= 1
    with pytest.raises(ValueError):
        MODEL.build(bytes(image), 0x80000001, 0x00315030)
