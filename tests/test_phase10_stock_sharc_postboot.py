import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_phase10_stock_sharc_postboot",
    ROOT / "tools/run_phase10_stock_sharc_postboot.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_fields_parse_decimal_and_hex_values():
    assert MODULE.fields("phase=3 request_id=0x80000000 error=-7") == {
        "phase": "3", "request_id": "0x80000000", "error": "-7"
    }


def test_stock_result_accepts_explicit_failure_or_expiry():
    assert MODULE.rejected_stock_result([
        "phase=2 request_id=0x80000000 error=0 value_bits=0x0",
        "phase=4 request_id=0x80000000 error=-1 value_bits=0x0",
    ])["phase"] == "4"
    assert MODULE.rejected_stock_result([
        "phase=3 request_id=0x80000000 error=9 value_bits=0x0"
    ])["error"] == "9"


def test_stock_result_rejects_pben_success_and_nonterminal():
    with pytest.raises(ValueError, match="still succeeds"):
        MODULE.rejected_stock_result([
            "phase=3 request_id=0x80000000 error=0 value_bits=0x41041"
        ])
    with pytest.raises(ValueError, match="terminal"):
        MODULE.rejected_stock_result([
            "phase=2 request_id=0x80000000 error=0 value_bits=0x0"
        ])
