"""Pin generic USB descriptor allocation; no data-buffer safety claim."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_usb_descriptor_geometry():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)

    def raw(address, size):
        element = next(e for e in elements if e.destination <= address
                       and address + size <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset + size]

    assert struct.unpack('<I', raw(0x10011C38, 4))[0] == 0x2000D000
    assert struct.unpack('<I', raw(0x10011C40, 4))[0] == 0x2000C800
    assert raw(0x100119B4, 4) == bytes.fromhex('4f f4 40 72')
    assert raw(0x100119C2, 4) == bytes.fromhex('4f f4 c0 72')
    assert raw(0x100119EA, 16) == bytes.fromhex(
        '03 eb 45 03 52 19 20 35 b5 f5 c0 7f 9a 60 f3 d1')
    for index in range(12):
        td = 0x2000D000 + index * 32
        qh = 0x2000C800 + index * 64
        assert td + 32 <= 0x2000D180
        assert qh + 64 <= 0x2000CB00
        assert td >= 0x2000C000 and qh >= 0x2000C000

    # Concrete non-audio OUT registrations, not generic caller pointers.
    assert struct.unpack('<II', raw(0x100845C8, 8)) == (0x10004F38, 0x10005138)
    for address in (0x10084572, 0x1008458A):
        assert raw(address, 4) == bytes.fromhex('4f f4 00 72')
    assert raw(0x100845AA, 4) == bytes.fromhex('8e f7 5f fe')
    for base in (0x10004F38, 0x10005138):
        assert base + 512 <= 0x10005338
    assert raw(0x100127DA, 6) == bytes.fromhex('40 2b 28 bf 40 23')
    # This clamp is only EP0 IN; OUT setup uses wLength without this clamp.
    assert raw(0x10012F82, 8) == bytes.fromhex('b0 f8 2e 31 00 f1 2a 02')

    # Concrete EP0 owner and installed application callback. These checks do
    # not establish a stock OUT-length bound: the inspected arm lacks one.
    assert struct.unpack('<I', raw(0x1000BAFC, 4))[0] == 0x100059C4
    assert struct.unpack('<I', raw(0x1000BB10, 4))[0] == 0x1000B8FD
    assert 0x100059C4 + 0x2A == 0x100059EE
    assert 0x100059C4 + 0x6A == 0x10005A2E
    assert raw(0x1000B912, 4) == bytes.fromhex('bd f8 06 40')
    assert raw(0x1000B95E, 4) == bytes.fromhex('02 2d 1d d1')
