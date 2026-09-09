"""Pin one computed-buffer path; not a whole-bank ownership certificate."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_serial_selector_and_initial_clear():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)

    def raw(address, length):
        element = next(e for e in elements if e.destination <= address
                       and address + length <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset + length]

    def word(address):
        return struct.unpack('<I', raw(address, 4))[0]

    assert raw(0x1000F844, 38) == bytes.fromhex(
        '09 4b 1a 78 01 32 d2 b2 01 2a 1a 70 01 d9 00 22 '
        '1a 70 1a 78 05 4b 4f f4 81 61 01 fb 02 32 04 4b '
        '00 20 1a 60 70 47')
    assert [word(a) for a in (0x1000F86C, 0x1000F870, 0x1000F874)] == [
        0x100007D2, 0x20000000, 0x10008838]
    assert [word(a) for a in (0x10010610, 0x10010614, 0x10010618)] == [
        0x100007D2, 0x20000000, 0x10008838]
    # R2 remains the third memset argument as well as the MLA multiplier.
    assert raw(0x10010564, 22) == bytes.fromhex(
        '4f f4 81 62 18 78 2a 4b 00 21 02 fb 00 30 29 4b '
        '18 60 70 f0 6f fb')
    for previous in range(256):
        index = (previous + 1) & 255
        if index > 1:
            index = 0
        assert index in (0, 1)
        assert 0x20000000 + index * 0x408 + 0x408 <= 0x20000810

    # The parser uses this very pointer, but does not cap its second read
    # to a slot. Source-ring wrapping is NOT destination-buffer wrapping.
    assert word(0x100102E0) == 0x10008838
    assert raw(0x10010294, 18) == bytes.fromhex(
        'ca 78 8b 78 01 32 1b 02 04 31 00 98 d2 18 ff f7 55 fb')
    assert raw(0x1000F950, 8) == bytes.fromhex('38 b5 04 46 fe f7 a2 fb')
    assert raw(0x1000E110, 4) == bytes.fromhex('01 f8 01 6b')
    assert raw(0x1000E128, 8) == bytes.fromhex('c8 eb 05 05 00 2d bb d1')
    max_requested = 255 * 256 + 255 + 1
    assert max_requested == 65536
    assert max_requested > 0x408 - 4
    # Conditional on that input being received without earlier failure:
    for slot in (0x20000000, 0x20000408):
        assert slot + 4 + max_requested > 0x200020A4

    # UG217 7.75.3 table 10: reserved flags zero, ten-bit payload length.
    # This bounds compliant producer frames, not malformed input behavior.
    for payload_length in range(1024):
        high, low = divmod(payload_length, 256)
        assert high & 0xFC == 0
        stock_read_length = high * 256 + low + 1
        for slot in (0x20000000, 0x20000408):
            assert slot + 4 + stock_read_length <= slot + 0x408
    assert 0x408 - (4 + 1023 + 1) == 4

    # Shared serial ISR: bounds NEXT producer index, rejects a full ring,
    # stores through the OLD (inductively valid) index, then publishes next.
    assert word(0x10016AA0) == 0x10000384
    for address, port in ((0x10016AC4, 3), (0x10016ADC, 2),
                          (0x10016AF4, 1), (0x10016B0C, 0)):
        assert raw(address, 2) == bytes((port, 0x20))
    assert raw(0x10016A46, 36) == bytes.fromhex(
        '08 69 d1 f8 04 90 83 18 d1 f8 14 80 4b 45 28 bf '
        '00 23 98 45 e1 d0 5c f8 07 70 9d f8 07 c0 '
        '07 f8 00 c0 0b 61')
    for base, capacity in ((0x20000F60, 0x800), (0x20001760, 0x100)):
        # Inductive producer invariant, initialized to zero by de24.
        # Check both full/drop and non-full/store outcomes for each index.
        for current in range(capacity):
            next_index = current + 1
            if next_index >= capacity:
                next_index = 0
            assert 0 <= next_index < capacity
            for consumer in (next_index, current):
                if consumer != next_index:
                    assert base <= base + current < base + capacity
                    published = next_index
                else:
                    published = current
                assert 0 <= published < capacity
