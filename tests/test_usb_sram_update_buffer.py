"""Stock update-buffer provenance; no live request or overflow experiment."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes


def test_exports_match_pinned_stock_bytes():
    raw = stock_bytes()
    names = ('dc00-users', 'stream-read-raw', 'usb-stream-object-raw',
             'stream-install-raw', 'stream-vtable-raw', 'concrete-read-raw',
             'ring-read-raw')
    count = 0
    for name in names:
        path = ROOT / f'evidence/derived/firmware/phase6/usb-sram-{name}.txt'
        for line in path.read_text().splitlines():
            m = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
            assert m, line
            data = bytes.fromhex(m[2])
            assert raw(int(m[1], 16), len(data)) == data
            count += 1
    assert count > 400


def test_stream_binding_and_read_loop_have_no_total_capacity_clamp():
    raw = stock_bytes()
    word = lambda a: struct.unpack('<I', raw(a, 4))[0]
    assert word(0x1000BA0C) == 0x10008D8C
    assert word(0x1000BAF8) == 0x10008D8C
    assert word(0x1000BA04) == 0x1000BB20
    assert word(0x1000BB20) == 0x1000B7BD
    # Install vtable in stream object, then generic read invokes vtable[0].
    assert raw(0x1000B9F8, 8) == bytes.fromhex('02 4b a5 60 e7 60 23 60')
    assert raw(0x100845D0, 24) == bytes.fromhex(
        '10 b5 03 68 14 46 1b 68 98 47 00 28 03 db '
        'a0 42 18 bf 6f f0 28 00 10 bd')
    # Requested total retained in R7; R5 remaining, R6 destination. Loop
    # subtracts each chunk, advances destination and repeats until zero.
    assert raw(0x1000B7C0, 12) == bytes.fromhex(
        '17 46 0e 46 ff f7 bc ff 3d 46 04 46')
    assert raw(0x1000B7F2, 24) == bytes.fromhex(
        '31 46 2a 46 63 68 ff f7 b1 ff 00 28 04 db '
        '2d 1a 36 18 00 2d e2 d1 38 46')
    # Ring helper limits only this chunk to available/requested bytes and
    # copies to caller's advancing destination, not a fixed 0xc0-byte window.
    assert raw(0x1000B77E, 6) == bytes.fromhex('55 45 28 bf 55 46')
    assert raw(0x1000B79E, 12) == bytes.fromhex(
        '31 68 2a 46 41 44 20 46 75 f0 1c f9')


def test_arithmetic_witness_not_live_corruption_claim():
    # A hypothetical 257-word update body already overlaps 0x2000e000.
    # This models successful reads only, not protocol reachability or hardware.
    base, proposed = 0x2000DC00, 0x2000E000
    assert base + 256 * 4 == proposed
    remaining = 257 * 4
    destination = base
    chunks = []
    while remaining:
        chunk = min(remaining, 0xBF)  # even a small ring does not bound total
        chunks.append(chunk)
        remaining -= chunk
        destination += chunk
    assert len(chunks) > 1 and destination == proposed + 4
