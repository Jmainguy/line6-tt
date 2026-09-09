from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_image_pointer_range import scan


def stock():
    return (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()


def test_known_usb_state_literals_and_half_open_boundary():
    assert scan(stock(), 0x10004EE4, 0x10004F34) == [
        dict(site=0x10013324, value=0x10004EE4)]
    assert scan(stock(), 0x10005338, 0x10005350) == [
        dict(site=0x100845C0, value=0x10005340),
        dict(site=0x100845C4, value=0x10005338)]
    assert scan(stock(), 0x10005338, 0x10005340) == [
        dict(site=0x100845C4, value=0x10005338)]


def test_reject_unknown_image_and_invalid_range():
    with pytest.raises(ValueError):
        scan(b'not the stock image', 1, 2)
    for start, end in ((2, 2), (3, 2), (-1, 2), (0, 0x100000001)):
        with pytest.raises(ValueError):
            scan(stock(), start, end)


def test_descriptor_range_inventory_is_not_pointer_proof():
    hits = scan(stock(), 0x2000C800, 0x2000D180)
    assert len(hits) == 16
    assert dict(site=0x10011C38, value=0x2000D000) in hits
    assert dict(site=0x10011C40, value=0x2000C800) in hits
    # These are branch-plus-MOV instruction bytes in the inspected exports.
    assert dict(site=0x10085F18, value=0x2000D106) in hits
    assert dict(site=0x10086860, value=0x2000D106) in hits
    assert dict(site=0x100868FA, value=0x2000D105) in hits
    assert scan(stock(), 0x400061B0, 0x400061B4) == []


def test_ahb_serial_buffer_records_have_runtime_copy_origins():
    assert scan(stock(), 0x10003528, 0x10003548) == [
        dict(site=0x10014EF8, value=0x10003528),
        dict(site=0x1001516C, value=0x10003528)]
    assert scan(stock(), 0x10003B38, 0x10003B58) == [
        dict(site=0x10014EE0, value=0x10003B38),
        dict(site=0x10015178, value=0x10003B38)]
    # These literals identify origins, not bounds on computed consumers.
    assert dict(site=0x10015260, value=0x20001760) in scan(
        stock(), 0x20001760, 0x20001761)
