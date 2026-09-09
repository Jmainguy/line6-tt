import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sharc_sru_references import analyze


def test_constant_enable_disable_routes_are_pinned():
    result = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    assert result["bounded_direct_access_count"] == 68
    assert result["literal_dit_o_pin_assignment_found"] is False
    assert result["dit_o_literal_loads"] == []
    routes = result["constant_routes"]
    assert len(routes) == 26
    assert [(r["field"], r["source"]) for r in routes if r["mode"] == "enable"] == [
      ("DAI_PB01_I", "DAI_PB14_O"), ("DAI_PB13_I", "PCG_CLKA_O"),
      ("DAI_PB19_I", "PCG_FSA_O"),
      *[(f"SPORT{i}_FS_I", "PCG_FSA_O") for i in range(5)],
      *[(f"SPORT{i}_CLK_I", "PCG_CLKA_O") for i in range(5)],
    ]
    assert [(r["field"], r["source"]) for r in routes if r["mode"] == "disable"] == [
      ("DAI_PB01_I", "LOW"), ("DAI_PB13_I", "LOW"), ("DAI_PB19_I", "LOW"),
      *[(f"SPORT{i}_FS_I", "LOW") for i in range(5)],
      *[(f"SPORT{i}_CLK_I", "LOW") for i in range(5)],
    ]


def test_wrong_image_rejected():
    data = bytearray((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        analyze(bytes(data))
