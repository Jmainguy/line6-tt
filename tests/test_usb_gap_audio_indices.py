"""Conditional audio descriptor confinement, not whole-device ownership proof."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes


def test_raw_audio_callback_export_matches_stock():
    raw = stock_bytes()
    path = ROOT/'evidence/derived/firmware/phase6/usb-gap-audio-completion-raw.txt'
    count = 0
    for line in path.read_text().splitlines():
        match = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
        assert match, line
        data = bytes.fromhex(match[2])
        assert raw(int(match[1], 16), len(data)) == data
        count += 1
    assert count > 300


def test_descriptor_selection_then_modulo_four_publication():
    raw = stock_bytes()
    # OUT selects descriptor from the OLD byte index, then updates modulo 4.
    assert raw(0x1000BF04, 10) == bytes.fromhex('95 f8 3a 40 6b 6b 64 01 1c 19')
    assert raw(0x1000BF7A, 22) == bytes.fromhex(
        '95 f8 3a 30 01 33 85 f8 3a 30 95 f8 3a 30 '
        '03 f0 03 03 85 f8 3a 30')
    # IN likewise uses old halfword index before publishing its successor.
    assert raw(0x1000C0E2, 34) == bytes.fromhex(
        'b5 f8 40 40 2a 6b a4 b2 64 01 14 19 '
        'b5 f8 40 20 01 32 a5 f8 40 20 b5 f8 40 20 '
        '02 f0 03 02 a5 f8 40 20')
    # Initialization sets these indices to zero on the respective arm paths.
    assert raw(0x1000BDEA, 4) == bytes.fromhex('84 f8 3a 70')
    assert raw(0x1000BE2C, 4) == bytes.fromhex('a4 f8 40 a0')
    # Highest descriptor word actually written by these completion paths.
    assert raw(0x1000BFCC, 2) == raw(0x1000C1B6, 2) == bytes.fromhex('e3 61')


def test_valid_index_induction_and_corrupt_index_counterexample():
    gaps = ((0x2000D480, 0x2000D800), (0x2000D880, 0x2000DC00))
    for base in (0x2000D400, 0x2000D800):
        for initial in range(4):
            index = initial
            for _ in range(100):
                descriptor = base + index*32
                assert base <= descriptor and descriptor + 32 <= base + 128
                for offset in (4, 8, 12, 20, 24, 28):
                    assert all(descriptor+offset+4 <= a or descriptor+offset >= b
                               for a, b in gaps)
                index = (index+1)&3
        # Masking the successor does NOT sanitize the old index. Do not turn
        # the conditional invariant into an arbitrary-memory-corruption claim.
        bad = 4
        assert base + bad*32 == base+128
        assert (bad+1)&3 == 1
