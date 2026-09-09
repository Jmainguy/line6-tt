"""Positive stock scratch-buffer evidence, not a maximum allocation proof."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes
from scan_thumb_calls import branch_target
from inventory_usb_sram import analyze


def test_low_gap_raw_exports_match_pinned_stock():
    raw = stock_bytes()
    for name in ('usb-sram-low-gap-raw', 'usb-sram-low-gap-writer-raw'):
        lines = (ROOT / f'evidence/derived/firmware/phase6/{name}.txt').read_text().splitlines()
        assert lines
        for line in lines:
            match = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
            assert match, line
            data = bytes.fromhex(match[2])
            assert raw(int(match[1], 16), len(data)) == data


def test_packet_builder_uses_low_gap_and_not_a_ten_bit_length_clamp():
    raw = stock_bytes()
    assert raw(0x1000F8B0, 4) == struct.pack('<I', 0x2000C000)
    # Header length encoding masks r3, but r5 retains the complete r2 length.
    assert raw(0x1000F890, 6) == bytes.fromhex('02 f4 40 73 15 46')
    assert raw(0x1000F8A0, 6) == bytes.fromhex('20 1d f6 43 64 19')
    assert branch_target(0x1000F8A6, *struct.unpack('<HH', raw(0x1000F8A6, 4))) == 0x100809E2
    # Trailer is base + original length + 4; returned packet size is length+5.
    assert raw(0x1000F8AA, 4) == bytes.fromhex('26 71 68 1d')
    report = analyze((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    scratch = next(b for b in report['unresolved_stock_buffers'] if b['start'] == 0x2000C000)
    assert scratch['end'] is None
    assert any(e['start'] == 0x2000C000 and e['end'] == 0x2000C800
               for e in report['conservative_exclusions'])
    assert report['placement_authorized'] is False
