import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "decode_sharc_pben_live", ROOT / "tools" / "decode_sharc_pben_live.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_live_words_decode_exact_output_pins():
    result = MODULE.decode([0x00041041, 0x00000001, 0x00001000, 0x00040000])
    assert result["output_pins"] == [1, 2, 3, 4, 6, 13, 19]
    assert len(result["fields"]) == 20


def test_rejects_reserved_bits_and_non_boolean_selector():
    for words in ([0x40000000, 0, 0, 0], [2, 0, 0, 0]):
        try:
            MODULE.decode(words)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid PBEN word accepted")
