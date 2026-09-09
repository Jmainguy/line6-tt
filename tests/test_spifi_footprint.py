import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from analyze_spifi_footprint import analyze


@pytest.mark.parametrize('version,length', [
    ('2.00.00', 0x15814), ('2.10.00', 0x15814),
    ('2.50.02', 0x15824), ('2.61.00', 0x1D004)])
@pytest.mark.parametrize('slot,base', [(0, 0x10000), (1, 0x40000)])
def test_saved_main_recovery_headers(version, length, slot, base):
    image = (ROOT / f'evidence/derived/versions/{version}/l6ia/image-{slot:02d}-decoded.bin').read_bytes()
    report = analyze(image)
    assert report['flags'] == 0
    assert report['secondary_length'] == length
    assert report['runtime'] == base + 0x14000000
    assert report['payload'] == [base, base + length]
    assert report['sector_erases'] == [base, base + 0x20000]
    assert report['page_writes'] == [base, base + ((length+255)//256)*256]
    assert report['partial_page_tail_bytes'] == 256-length%256
    assert report['placement_authorized'] is False
    assert report['physical_capacity_verified'] is False


@pytest.mark.parametrize('field,value', [
    (0xC, 3), (0x20, 1), (0x20, 2), (0x28, 0), (0x28, 0x1D003),
    (0x28, 0x40001), (0x2C, 0x14020000), (0x30, 0x10001)])
def test_rejects_unsupported_or_inconsistent_header(field, value):
    data = bytearray((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    struct.pack_into('<I', data, field, value)
    with pytest.raises(ValueError):
        analyze(bytes(data))


def test_crc_corruption_is_not_a_footprint():
    data = bytearray((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    data[-1] ^= 1
    with pytest.raises(ValueError, match='CRC mismatch'):
        analyze(bytes(data))
