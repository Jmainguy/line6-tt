"""A gap inventory must never promote negative evidence to placement permission."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from inventory_usb_sram import analyze, BANK, KNOWN


def test_pinned_inventory_and_non_authorization():
    report = analyze((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    gaps = report['gaps_between_known_allocations']
    assert [(g['start'], g['end']) for g in gaps] == [
        (0x2000C000, 0x2000C800), (0x2000CB00, 0x2000D000),
        (0x2000D180, 0x2000D400), (0x2000D480, 0x2000D800),
        (0x2000D880, 0x20010000),
    ]
    assert report['largest_gap_bytes'] == 10112
    assert report['unresolved_stock_buffers'][0]['start'] == 0x2000DC00
    assert report['unresolved_stock_buffers'][0]['end'] is None
    assert sum(g['bytes'] for g in gaps) + sum(b-a for _, a, b in KNOWN) == BANK[1]-BANK[0]
    assert report['placement_authorized'] is False
    assert report['etb_config_address'] == 0x40043128
    assert report['required_etb_config_bit0'] == 1
    leads = report['priority_audit_leads']
    assert [(g['start'], g['end'], g['bytes']) for g in leads] == [
        (0x2000D480, 0x2000D800, 896), (0x2000D880, 0x2000DC00, 896)]
    assert [len(g['literal_candidates']) for g in leads] == [0, 4]
    for g in leads:
        for excluded in report['conservative_exclusions']:
            assert g['end'] <= excluded['start'] or g['start'] >= excluded['end']
    for g in gaps:
        assert all(g['start'] <= h['value'] < g['end'] for h in g['literal_candidates'])
        assert all(g['end'] <= a or g['start'] >= b for _, a, b in KNOWN)


def test_rejects_unpinned_image():
    with pytest.raises(ValueError, match='pinned stock'):
        analyze(bytes(100))
