import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_phase10_final_recovery_inventory",
    ROOT / "tools/run_phase10_final_recovery_inventory.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def inventory(rows=range(6), version="0x02610000", status=1, types=None):
    types = MODULE.EXPECTED_TYPES if types is None else types
    return "\n".join(
        f"image_id={image_id} status={status} version={version} "
        f"type={types[image_id]} device_id=4 flag0=0 flag1=0 metadata_count=0"
        for image_id in rows
    )


def test_parse_inventory_accepts_exact_stock_set():
    rows = MODULE.parse_inventory(inventory())
    assert [row["type"] for row in rows] == [2, 3, 2, 2, 6, 6]


@pytest.mark.parametrize(
    "payload,match",
    [
        (inventory(range(5)), "IDs 0 through 5"),
        (inventory(status=0), "not healthy"),
        (inventory(version="0x02500002"), "not stock version"),
        (inventory(types=[2, 3, 2, 2, 6, 3]), "identity mismatch"),
    ],
)
def test_parse_inventory_rejects_non_stock_or_incomplete(payload, match):
    with pytest.raises(ValueError, match=match):
        MODULE.parse_inventory(payload)
