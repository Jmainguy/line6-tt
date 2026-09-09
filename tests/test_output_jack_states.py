import json
from pathlib import Path

import pytest

from analyze_output_jack_states import analyze


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/firmware/phase2/candidate/image-00-stock-decoded.bin"


def test_recovers_physical_jack_state_publication_path():
    result = analyze(IMAGE.read_bytes())
    assert result["bitmask_address"] == 0x10002A04
    assert result["gpio_pairs"] == [[0, 14], [0, 11], [1, 7], [1, 11], [2, 4]]
    assert [
        (item["selector"], item["bitmask"], item["property"])
        for item in result["published_properties"]
    ] == [
        (1, 0x02, "Ampout"),
        (2, 0x04, "MainOutR"),
        (3, 0x08, "MainOutL"),
        (4, 0x10, "Headphone"),
    ]
    assert result["poll"]["selectors_polled"] == [0, 1, 2, 3, 4]
    assert "not independent output enable/mute controls" in result["conclusion"]


def test_rejects_unpinned_or_modified_firmware():
    image = bytearray(IMAGE.read_bytes())
    image[-1] ^= 1
    with pytest.raises(ValueError, match="pinned stock"):
        analyze(bytes(image))


def test_checked_in_result_is_reproducible():
    expected = json.loads(
        (ROOT / "evidence/derived/firmware/phase10/output-jack-states-v1.json").read_text()
    )
    assert analyze(IMAGE.read_bytes()) == expected
