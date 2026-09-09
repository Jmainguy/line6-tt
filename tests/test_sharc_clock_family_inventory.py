import importlib.util
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "sharc_clock_family_inventory", ROOT / "tools" / "sharc_clock_family_inventory.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_stock_has_only_exact_48k_family_constants():
    image = (ROOT / "evidence/derived/versions/2.61.00/l6ia/image-04-decoded.bin").read_bytes()
    result = MODULE.inventory(image)
    assert result["present"] == [48000, 12288000]
    assert [entry["address"] for entry in result["hits"]["48000"]] == [0x8CC3B, 0x8F518]
    assert [entry["address"] for entry in result["hits"]["12288000"]] == [0x8CC3A]
    assert 44100 in result["absent"]
    assert 11289600 in result["absent"]
    assert 22579200 in result["absent"]


def test_rejects_unpinned_image():
    try:
        MODULE.inventory(b"not image 4")
    except ValueError:
        pass
    else:
        raise AssertionError("unpinned image accepted")
