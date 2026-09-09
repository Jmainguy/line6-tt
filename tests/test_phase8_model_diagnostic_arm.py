import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(path):
    subprocess.run(["bash", str(ROOT / "tools/build_phase8_model_diagnostic.sh"), str(path)], check=True)
    return (path / "diagnostic.bin").read_bytes()


def test_model_diagnostic_is_small_and_deterministic(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    a, b = build(one), build(two)
    assert a == b
    assert len(a) <= 0x400
    assert a[:8] == b"AGT1\x01\x00\x00\x00"
    assert hashlib.sha256(a).digest() == hashlib.sha256(b).digest()
    layout = (one / "layout.txt").read_text()
    assert "tt_phase8_model_diagnostic" in layout
    assert "There are no relocations" in layout
    disassembly = (one / "disassembly.txt").read_text()
    assert "10007748" in disassembly.lower()
