"""Computed descriptor extents: conservative bounds, not caller reachability."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes


def test_index_and_builder_raw_exports():
    raw = stock_bytes()
    for name in ('endpoint-index-raw', 'transfer-builder-raw'):
        for line in (ROOT / f'evidence/derived/firmware/phase6/usb-sram-{name}.txt').read_text().splitlines():
            match = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
            assert match, line
            data = bytes.fromhex(match[2])
            assert raw(int(match[1], 16), len(data)) == data
    assert raw(0x100118E4, 18) == bytes.fromhex(
        '03 46 00 f0 0f 00 40 00 13 f0 80 0f 18 bf 01 30 70 47')
    assert raw(0x10011A9E, 8) == bytes.fromhex('47 01 80 46 09 eb 07 05')


def test_all_endpoint_bytes_and_half_open_envelopes():
    indexes = {2 * (ep & 15) + bool(ep & 0x80) for ep in range(256)}
    assert indexes == set(range(32))
    for index in indexes:
        assert 0x2000C800 <= 0x2000C800 + index * 64 < 0x2000D000
        assert 0x2000C800 + index * 64 + 64 <= 0x2000D000
        assert 0x2000D000 + index * 32 + 32 <= 0x2000D400
    # Startup's twelve entries do not bound every generic builder argument.
    assert 0x2000C800 + 12 * 64 == 0x2000CB00
    assert 0x2000D000 + 12 * 32 == 0x2000D180
    # These candidate gaps are above both conservative index envelopes.
    for a, b in ((0x2000D480, 0x2000D800), (0x2000D880, 0x2000DC00)):
        assert a >= 0x2000D400 and b <= 0x2000DC00
