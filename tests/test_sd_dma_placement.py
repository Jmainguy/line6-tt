"""Image-pinned SD descriptor bounds, not a data-buffer ownership proof."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_sd_descriptor_builder_bounds():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)

    def raw(address, size):
        element = next(e for e in elements if e.destination <= address
                       and address + size <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset + size]

    assert raw(0x1000C890, 4) == bytes.fromhex('b1 f5 00 4f')
    assert raw(0x1000C896, 2) == bytes.fromhex('34 d8')
    assert raw(0x1000C8B2, 12) == bytes.fromhex(
        'b1 f5 80 5f 34 bf 0c 46 4f f4 80 54')
    assert raw(0x1000C8C0, 4) == bytes.fromhex('03 eb 02 16')
    assert raw(0x1000C8D8, 12) == bytes.fromhex(
        '09 1b 0c bf 45 f0 04 05 45 f0 02 05')
    flags0, flags1, base, dbaddr = struct.unpack('<IIII', raw(0x1000C908, 16))
    assert (flags0, flags1) == (0x80000010, 0x80000018)
    assert (base, dbaddr) == (0x100002E8, 0x40004088)
    for length in range(0x8001):
        descriptors = (length + 4095) // 4096
        assert 0 <= descriptors <= 8
        assert base + descriptors * 16 <= 0x10000368
    # This bound says nothing about caller-supplied DMA data addresses.

    # Fixed sector-pool context is shared by allocation and release.
    assert struct.unpack('<I', raw(0x1000C7DC, 4))[0] == 0x100086E8
    assert struct.unpack('<I', raw(0x1000C808, 4))[0] == 0x100086E8
    assert struct.unpack('<II', raw(0x1000D2D8, 8)) == (0x100086E8, 0x10007AD8)
    assert raw(0x1000C6E8, 16) == bytes.fromhex(
        '25 b9 00 f0 73 f8 05 46 80 b1 00 26 01 23 13 fa')
    assert raw(0x1000C706, 4) == bytes.fromhex('a5 60 e6 60')
    assert raw(0x100802AA, 6) == bytes.fromhex('8c f7 93 fa 05 46')
    assert raw(0x100802B4, 2) == bytes.fromhex('01 22')
    assert raw(0x100802D8, 6) == bytes.fromhex('01 22 2a 70 28 46')
    assert raw(0x10080302, 2) == bytes.fromhex('01 22')
    assert raw(0x1008030A, 6) == bytes.fromhex('28 46 8c f7 78 fa')
    count = (0xC08 - 8) // 512
    assert count == 6
    for index in range(count):
        start = 0x10007AD8 + 8 + index * 512
        assert start + 512 <= 0x100086E0
