"""Pinned setup evidence; does not certify runtime DMA ownership."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_stock_audio_descriptor_setup_and_ranges():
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

    # Constructor supplies descriptor arrays and the two four-slot buffers.
    assert [word(a) for a in range(0x1000C524, 0x1000C534, 4)] == [
        0x2000D400, 0x2000D800, 0x20000AD8, 0x20000E58]
    assert raw(0x1000BD8E, 2) == bytes.fromhex('20 32')  # descriptor stride
    assert raw(0x1000BDCE, 2) == bytes.fromhex('38 36')  # sample-buffer stride
    assert raw(0x1000BDD0, 2) == bytes.fromhex('04 29')  # four slots
    assert raw(0x1000BDDC, 4) == bytes.fromhex('c8 f8 60 80')  # circular last link
    # Capture startup clears 0x38 *words*, not 0x38 bytes.
    assert raw(0x1000BD5C, 4) == bytes.fromhex('42 f8 04 1b')
    assert raw(0x1000BD62, 2) == bytes.fromhex('a1 8c')
    for start, end in ((0x20000AD8, 0x20000BB8),
                       (0x20000E58, 0x20000F38)):
        assert end - start == 4 * 0x38
        assert end <= 0x200020A4
    for start in (0x2000D400, 0x2000D800):
        assert 0x2000C000 <= start < start + 4 * 0x20 <= 0x20010000

    # The recovered occupancy controller has only three assignments on paths
    # reaching its context+0x48 store; pin the complete selection sequence.
    assert raw(0x1000BC74, 30) == bytes.fromhex(
        'd9 6d 11 f0 10 0f 06 d0 45 2a 06 d9 61 2a 8c bf '
        '38 22 30 22 02 e0 30 22 00 e0 28 22 9a 64')
    assert word(0x1000C3C4) == 0x1000BBD9  # installed Thumb callback
    assert raw(0x1000C3B2, 2) == bytes.fromhex('04 49')
    assert raw(0x1000C3B6, 4) == bytes.fromhex('ff f7 d9 ff')
    for length in (40, 48, 56):
        for base in (0x20000AD8, 0x20000E58):
            for slot in range(4):
                assert base + slot * 56 + length <= base + 224
