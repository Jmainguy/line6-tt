import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sharc_audio_reset_path import analyze


def test_startup_audio_reset_path_and_zero_provenance():
    result = analyze((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    assert [(x["address"], x["target"]) for x in result["startup_control_transfers"]] == [
      (0x8E649, 0x8CCDF), (0x8E64C, 0x8CF09)]
    assert [(x["address"], x["immediate"]) for x in result["m5_zero_assignments"]] == [
      (0x8C6CD, 0), (0x8C6FE, 0)]
    assert [(x["instruction"]["address"], x["register"], x["value"])
      for x in result["pcg_zero_writes"]] == [
      (0x8CF09, "PCG_CTLA0", 0), (0x8CF0A, "PCG_CTLB0", 0),
      (0x8CF0B, "PCG_CTLC0", 0), (0x8CF0C, "PCG_CTLA1", 0),
      (0x8CF0D, "PCG_CTLB1", 0), (0x8CF0E, "PCG_CTLC1", 0),
      (0x8CF0F, "PCG_PW1", 0), (0x8CF10, "PCG_PW2", 0),
      (0x8CF11, "PCG_SYNC1", 0), (0x8CF12, "PCG_SYNC2", 0)]


def test_wrong_image_rejected():
    data = bytearray((ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        analyze(bytes(data))
