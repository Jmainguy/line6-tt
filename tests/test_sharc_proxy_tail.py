import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from sharc_proxy_tail import analyze


IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"
RESULT = ROOT / "evidence/derived/firmware/phase10/sharc-proxy-tail-v1.json"


def test_operation_21_is_bounded_dit_control():
    result = analyze(IMAGE.read_bytes())
    operation = result["operation_0x21"]
    assert operation["accepted_selector_shapes"] == [0x80, 0x81, 0x82, 13]
    assert operation["other_selector_error"] == -3
    assert result["ditctl_helpers"]["register"] == 0x24A0
    assert result["ditctl_helpers"]["set_bit_0"][1]["operation"] == "BSET"
    assert result["ditctl_helpers"]["clear_bit_0"][1]["operation"] == "BCLR"


def test_operation_21_selector_13_is_a_separate_scalar_path():
    result = analyze(IMAGE.read_bytes())
    scalar = result["selector_13_scalar_path"]
    assert scalar["entry"] == 0x9050C
    assert scalar["cache_address"] == 0xB7C91
    assert scalar["initialized_raw"] == 0x42F00000
    assert scalar["initialized_ieee754_binary32"] == 120.0
    assert scalar["handler_argument_load"]["ureg_name"] == "R4"
    assert "Tempo/BPM" in scalar["interpretation"]


def test_operation_22_is_only_structurally_named():
    result = analyze(IMAGE.read_bytes())
    operation = result["operation_0x22"]
    assert operation["global_state_word"] == 0xB40DE
    assert "unresolved" in operation["interpretation"]
    assert "rate setter" not in operation["interpretation"]


def test_rejects_modified_image():
    image = bytearray(IMAGE.read_bytes())
    image[-1] ^= 1
    with pytest.raises(ValueError, match="SHA-256"):
        analyze(bytes(image))


def test_checked_in_result_is_reproducible():
    assert analyze(IMAGE.read_bytes()) == json.loads(RESULT.read_text())
