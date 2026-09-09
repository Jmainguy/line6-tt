import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sharc_pcga_config import analyze


def test_constant_pcga_audio_frame_configuration():
    result = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    assert [(x["write_at"], x["register"], x["value"]) for x in result["writes"]] == [
      (0x8CF1D, "PCG_CTLA1", 0xC0400008),
      (0x8CF1F, "PCG_PW1", 0x01000100),
      (0x8CF21, "PCG_CTLA0", 0xC0000200),
    ]
    assert result["clock_divider"] == 8
    assert result["frame_sync_divider"] == 512
    assert result["serial_bits_per_frame"] == 64
    assert result["frame_sync_phase_input_clocks"] == 4
    assert result["half_serial_clock_input_clocks"] == 4
    assert result["pcga_pulse_width"] == 256
    assert result["clock_and_frame_sync_enable_bits"] == 3
    assert result["clock_source_selector"] == "PCG_EXTA_I"
    assert result["frame_sync_source_selector"] == "PCG_EXTA_I"


def test_wrong_image_rejected():
    data = bytearray((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        analyze(bytes(data))
