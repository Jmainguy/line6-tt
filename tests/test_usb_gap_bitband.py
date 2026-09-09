"""USB gap alias scan boundaries; no runtime ownership claim."""
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from scan_ahb_bitband import analyze, alias_bounds, scan_payload

GAPS = ((0x2000D480, 0x2000D800), (0x2000D880, 0x2000DC00))


@pytest.mark.parametrize('start,end', GAPS)
def test_byte_and_bit_boundaries_at_every_source_alignment(start, end):
    a, b = alias_bounds(start, end)
    assert b-a == (end-start)*32
    for address in (start, end-1):
        for bit in range(8):
            value = 0x22000000 + (address-0x20000000)*32 + bit*4
            for offset in range(4):
                blob = bytes(offset) + struct.pack('<I', value)
                hits = scan_payload(blob, 0x1000, 0x80, start, end)
                hit = next(h for h in hits if h['runtime'] == 0x1000+offset)
                assert (hit['byte_address'], hit['bit']) == (address, bit)
                assert hit['word_aligned'] and not hit['one_past_end']
    hit = scan_payload(struct.pack('<I', b), 0, 0, start, end)[0]
    assert hit['byte_address'] == end and hit['one_past_end']
    assert not scan_payload(struct.pack('<I', a-1), 0, 0, start, end)
    assert not scan_payload(struct.pack('<I', b+1), 0, 0, start, end)
    for fragment in (struct.pack('<I', a)[:2], struct.pack('<I', a)[2:]):
        assert not scan_payload(fragment, 0, 0, start, end)


def test_pinned_usb_gap_inventory_and_boundary_candidate():
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    first, second = [analyze(image, *gap) for gap in GAPS]
    assert (first['alias_start'], first['alias_end']) == (0x221A9000, 0x221B0000)
    assert (second['alias_start'], second['alias_end']) == (0x221B1000, 0x221B8000)
    assert len(first['literal_candidates']) == 1
    hit = first['literal_candidates'][0]
    assert (hit['runtime'], hit['value']) == (0x14013312, 0x221B0000)
    assert hit['one_past_end'] and hit['byte_address'] == 0x2000D800
    assert not second['literal_candidates']
    assert first['placement_authorized'] is second['placement_authorized'] is False
    export = (ROOT/'evidence/derived/firmware/phase6/usb-gap-bitband-classification.txt').read_text()
    assert re.findall(r'^SITE (\w+) value=(\w+)', export, re.M) == [('14013312', '221b0000')]
    assert export.count('instruction=none') == 4
    assert struct.unpack_from('<I', image, hit['file_offset'])[0] == hit['value']
    # Boundary candidate is retained, NOT presented as proven code or a pointer.
    with pytest.raises(ValueError, match='pinned'):
        analyze(image[:-1], *GAPS[0])


@pytest.mark.parametrize('start,end', [(0x1FFFFFFF, 0x20000004),
    (0x20000000, 0x20100001), (0x2000D800, 0x2000D480),
    (0x2000D480, 0x2000D480)])
def test_reject_invalid_window(start, end):
    with pytest.raises(ValueError, match='bit-band window'):
        alias_bounds(start, end)
