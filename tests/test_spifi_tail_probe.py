import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from probe_spifi_tail import extend_for_offline_test, START, END
from analyze_spifi_footprint import analyze
from amplifi_loader_elements import parse_primary_elements


@pytest.mark.parametrize('size', [1, 2, 255, 256, 257, 4096, 12031, 12032])
def test_same_sector_extension_preserves_stock(size):
    stock = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    payload = bytes(i % 251 for i in range(size))
    result = extend_for_offline_test(stock, payload)
    assert result == extend_for_offline_test(stock, payload)
    split = struct.unpack_from('<I', stock, 4)[0]
    offset = split + START - 0x14010000
    assert result[len(stock):offset] == b'\xff' * 252
    assert result[offset:offset+size] == payload
    assert result[offset+size:] == b'\xff' * ((-size) % 256)
    assert parse_primary_elements(stock) == parse_primary_elements(result)
    assert result[0x34:len(stock)] == stock[0x34:]
    assert result[:0x24] == stock[:0x24]
    assert result[0x2c:0x34] == stock[0x2c:0x34]
    report = analyze(result)
    assert report['sector_erases'] == [0x10000, 0x30000]
    assert report['partial_page_tail_bytes'] == 0
    assert report['page_writes'][1] <= 0x30000
    assert report['placement_authorized'] is False
    assert END - START == 12032


@pytest.mark.parametrize('payload', [b'', bytes(12033)])
def test_rejects_nonfitting_payload(payload):
    stock = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    with pytest.raises(ValueError, match='fit'):
        extend_for_offline_test(stock, payload)


def test_recovery_cannot_be_used_as_extension_target():
    recovery = (ROOT / 'evidence/derived/versions/2.61.00/l6ia/image-01-decoded.bin').read_bytes()
    with pytest.raises(ValueError, match='MainCode'):
        extend_for_offline_test(recovery, b'\x70\x47')
