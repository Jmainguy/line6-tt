import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_phase6_slot_bridge_candidate import STOCK_SHA  # noqa: E402
from package_sharc_pben_snapshot import package  # noqa: E402


STOCK = ROOT / "evidence/incoming/ToneMatchDesktop_v2_61_00.tmf"


def test_package_changes_only_image_four_and_round_trips():
    raw = STOCK.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == STOCK_SHA
    candidate1, image1, manifest1 = package(raw)
    candidate2, image2, manifest2 = package(raw)
    assert candidate1 == candidate2
    assert image1 == image2
    assert manifest1 == manifest2
    assert manifest1["candidate_tmf_sha256"] == hashlib.sha256(candidate1).hexdigest()
    assert manifest1["candidate_sha256"] == hashlib.sha256(image1).hexdigest()
    assert manifest1["image_id"] == 4
    assert manifest1["all_other_image_records_identical"] is True
    assert manifest1["archive_round_trip_valid"] is True


def test_package_rejects_wrong_tmf():
    raw = bytearray(STOCK.read_bytes())
    raw[-1] ^= 1
    with pytest.raises(ValueError, match="pinned"):
        package(bytes(raw))
