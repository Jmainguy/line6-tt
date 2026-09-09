import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from lpc_proxy_vtable_calls import analyze, scan_region


IMAGE = ROOT / "evidence/derived/l6ia/image-00-decoded.bin"
RESULT = ROOT / "evidence/derived/firmware/phase10/lpc-proxy-vtable-calls-v1.json"


def ldr(target: int, base: int, displacement: int) -> bytes:
    word = 0x6800 | ((displacement // 4) << 6) | (base << 3) | target
    return word.to_bytes(2, "little")


def blx(register: int) -> bytes:
    return (0x4780 | (register << 3)).to_bytes(2, "little")


def test_recognizes_object_vtable_slot_call_chain():
    payload = ldr(3, 6, 0) + b"\x30\x46" + ldr(3, 3, 0x58) + b"\x21\x46" + blx(3)
    assert scan_region(payload, 0x1000) == [
        {
            "slot": 0x58,
            "source_load": 0x1000,
            "method_load": 0x1004,
            "call": 0x1008,
            "object_register": 6,
            "vtable_register": 3,
            "method_register": 3,
        }
    ]


def test_rejects_plain_object_field_callback_and_wrong_blx_register():
    plain_field = ldr(3, 6, 0x58) + blx(3)
    wrong_call = ldr(3, 6, 0) + ldr(2, 3, 0x58) + blx(3)
    assert scan_region(plain_field, 0x2000) == []
    assert scan_region(wrong_call, 0x3000) == []


def test_stock_tail_slot_coverage_is_pinned():
    result = analyze(IMAGE.read_bytes())
    assert result["slots"]["0x58"] == []
    assert result["slots"]["0x5c"] == []
    assert result["slots"]["0x48"] == [
        {
            "slot": 0x48,
            "source_load": 0x100832AC,
            "method_load": 0x100832B0,
            "call": 0x100832B4,
            "object_register": 6,
            "vtable_register": 3,
            "method_register": 3,
        }
    ]


def test_rejects_modified_image():
    image = bytearray(IMAGE.read_bytes())
    image[-1] ^= 1
    with pytest.raises(ValueError, match="SHA-256"):
        analyze(bytes(image))


def test_checked_in_result_is_reproducible():
    assert analyze(IMAGE.read_bytes()) == json.loads(RESULT.read_text())
