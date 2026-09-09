"""Pin SSP count scaling and the normal double-buffer layout, not all DMA."""
import hashlib
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_ssp_doublebuffer_count_and_extent():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)

    def raw(address, size):
        element = next(e for e in elements if e.destination <= address
                       and address + size <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset + size]

    assert raw(0x1000DAD6, 4) == bytes.fromhex('01 24 a2 40')
    assert raw(0x1000DB22, 4) == bytes.fromhex('01 25 aa 40')
    assert raw(0x1000E978, 10) == bytes.fromhex('01 33 01 2b 88 bf 00 23 5d 02')
    assert raw(0x1000E99C, 2) == bytes.fromhex('80 22')
    assert raw(0x1000E9A6, 2) == bytes.fromhex('80 22')
    bases = struct.unpack('<II', raw(0x1000973C, 8))
    assert bases == (0x10001340, 0x10001778)
    transfer_bytes = (0x80 << 1) * 2
    assert transfer_bytes == 512
    for base, expected_end in zip(bases, (0x10001740, 0x10001B78)):
        for half in (0, 1):
            assert base + (half << 9) + transfer_bytes <= expected_end
        assert base + 2 * transfer_bytes == expected_end
        assert expected_end < 0x10008EE0
