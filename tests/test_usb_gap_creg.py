"""Pinned CREG literal paths: neither positive hit accesses ETBCFG."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes
from amplifi_loader_elements import parse_primary_elements


def test_creg_literal_inventory_in_all_mapped_payloads():
    raw = stock_bytes()  # requires pinned image identity
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    elements = parse_primary_elements(image)
    split = struct.unpack_from('<I', image, 4)[0]
    secondary = struct.unpack_from('<I', image, 0x2c)[0]
    payloads = [(e.data_offset, e.data_end, e.destination) for e in elements]
    payloads.append((split, len(image), secondary))
    hits, alias_hits = [], []
    # Peripheral bit-band alias of ETBCFG byte addresses, not SRAM aliases.
    alias_start = 0x42000000 + (0x40043128-0x40000000)*32
    alias_end = alias_start+4*32
    assert (alias_start, alias_end) == (0x42862500, 0x42862580)
    for first, last, runtime in payloads:
        for offset in range(first, last-3):
            value = struct.unpack_from('<I', image, offset)[0]
            if 0x40043000 <= value < 0x40043400:
                hits.append((runtime+offset-first, value))
            if alias_start <= value <= alias_end:
                alias_hits.append((runtime+offset-first, value))
    assert hits == [(0x1000EFF8, 0x4004311C), (0x10011910, 0x40043004)]
    assert alias_hits == []
    # Actual positive hits: load literal, access offset ZERO. Neither accesses
    # ETBCFG at base+0xc or base+0x124; there is no intervening base arithmetic.
    assert raw(0x1000EFE0, 16) == bytes.fromhex(
        '05 4b 1d 68 25 ea 04 04 44 ea 01 02 1a 60 30 bd')
    assert raw(0x100118F8, 24) == bytes.fromhex(
        '05 4b 20 b1 1a 68 22 f0 20 02 1a 60 70 47 '
        '1a 68 42 f0 20 02 1a 60 70 47')


def test_creg_raw_export_bytes():
    raw = stock_bytes()
    for line in (ROOT/'evidence/derived/firmware/phase6/usb-gap-creg-nearby-raw.txt').read_text().splitlines():
        m = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
        assert m, line
        data = bytes.fromhex(m[2])
        assert raw(int(m[1], 16), len(data)) == data
