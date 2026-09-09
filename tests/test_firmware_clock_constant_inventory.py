from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from firmware_clock_constant_inventory import inventory  # noqa: E402


CORPUS = ROOT / "evidence/derived/versions/2.61.00/l6ia"


def test_exact_corpus_has_only_aligned_sharc_12288000() -> None:
    result = inventory(CORPUS)
    assert result["present"] == {
        "12288000": [{"image_id": 4, "file_offset": 0x48F0, "byte_order": "big"}]
    }
    assert result["absent"] == [
        44100, 48000, 88200, 96000, 176400, 192000,
        11289600, 22579200, 24576000,
    ]
    assert len(result["images"]) == 10


def test_hash_mismatch_is_rejected(tmp_path: Path) -> None:
    for source in CORPUS.glob("image-*-decoded.bin"):
        (tmp_path / source.name).write_bytes(source.read_bytes())
    path = tmp_path / "image-00-decoded.bin"
    changed = bytearray(path.read_bytes())
    changed[-1] ^= 1
    path.write_bytes(changed)
    try:
        inventory(tmp_path)
    except ValueError as error:
        assert str(error) == "image 0 SHA-256 mismatch"
    else:
        raise AssertionError("changed corpus accepted")
