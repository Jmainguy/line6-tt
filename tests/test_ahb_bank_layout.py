"""Inventory consistency is not a substitute for the per-object evidence."""
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from ahb_bank_layout import report


def test_contiguous_stock_inventory_and_explicit_remaining_work():
    result = report((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    assert len(result['objects']) == 10
    assert sum(o['bytes'] for o in result['objects']) == 0x20A3
    assert result['known_layout_end'] == 0x200020A3
    assert result['alignment_bytes'] == 1
    assert result['candidate_bytes'] == 8028
    assert result['candidate_end'] == 0x20004000
    assert not result['placement_authorized']
    assert 'computed/indirect writers outside recovered objects' in result['remaining']
    assert all('intact state' in o['condition'] for o in result['objects']
               if o['name'].endswith('serial_rx_ring'))


def test_unknown_firmware_rejected():
    with pytest.raises(ValueError, match='pinned stock'):
        report(bytes(100))
