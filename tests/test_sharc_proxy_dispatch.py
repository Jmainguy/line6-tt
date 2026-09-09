import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from sharc_proxy_dispatch import analyze


IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"
RESULT = ROOT / "evidence/derived/firmware/phase10/sharc-proxy-dispatch-v1.json"


def test_recovers_application_proxy_header_and_operation_table():
    result = analyze(IMAGE.read_bytes())
    header = result["request_header_dispatch"]
    assert header["operation_encoding"] == "top 8 bits, one-based"
    assert header["payload_word_count_encoding"] == "low 24 bits"
    assert header["bounded_operations"] == [1, 34]
    table = result["operation_table"]
    assert len(table["entries"]) == 34
    assert [item["target"] for item in table["entries"][:15]] == [
        0x8F2E0, 0x8F300, 0x8F318, 0x8F333, 0x8F34E,
        0x8F367, 0x8F380, 0x8F399, 0x8F3B4, 0x8F3D1,
        0x8F3EC, 0x8F407, 0x8F420, 0x8F43B, 0x8F458,
    ]
    assert table["fallback_operations_within_table"] == [
        16, 17, 18, 19, 20, 21, 22, 23, 26, 27, 28, 29, 30, 31,
    ]
    assert [item["target"] for item in table["entries"][31:]] == [
        0x8F4AC, 0x8F4C3, 0x8F4FD,
    ]


def test_operation_0x20_query_3_returns_48000():
    result = analyze(IMAGE.read_bytes())
    query = result["operation_0x20_query"]
    assert query["bounded_queries"] == [1, 12]
    assert [item["target"] for item in query["entries"]] == [
        0x8F510, 0x8F513, 0x8F518,
        0x8F512, 0x8F512, 0x8F512, 0x8F512, 0x8F512,
        0x8F512, 0x8F512, 0x8F512, 0x8F51C,
    ]
    assert query["sample_rate_query"]["query"] == 3
    assert query["sample_rate_query"]["literal_load"]["immediate"] == 48000
    assert result["request_specimen"]["header_word"] == 0x20000001
    assert result["request_specimen"]["payload_words"] == [3]


def test_rejects_modified_image():
    image = bytearray(IMAGE.read_bytes())
    image[-1] ^= 1
    with pytest.raises(ValueError, match="SHA-256"):
        analyze(bytes(image))


def test_checked_in_result_is_reproducible():
    assert analyze(IMAGE.read_bytes()) == json.loads(RESULT.read_text())
