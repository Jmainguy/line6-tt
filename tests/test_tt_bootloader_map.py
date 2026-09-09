import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from tt_bootloader_map import BootImage


@pytest.fixture
def image():
    return BootImage((ROOT/'evidence/acquisitions/u6-20260831/u6-first.bin').read_bytes())


def test_mapping_and_startup_copy(image):
    assert image.data[0x162:0x174] == bytes.fromhex('5b1a05d012f8014b01f8014b013bf9dc7047')
    assert image.report()['copy_source_flash'] == [0x1be8, 0x2d10]
    assert image.report()['relocated_entry'] == 0x10000d79
    assert image.raw_ram(0x10000d78, 4) == bytes.fromhex('2de9f041')
    for addr, size in [(0x100007b7, 1), (0x100018e0, 1), (0x10001000, -1)]:
        with pytest.raises(ValueError):
            image.raw_ram(addr, size)


def test_actual_tt_descriptor_count_next_offset_and_chunk(image):
    assert image.raw_ram(0x10000cd0, 2) == bytes.fromhex('0b69')
    assert image.raw_ram(0x10000d16, 12) == bytes.fromhex('39680c220b68384669469847')
    assert image.raw_ram(0x10000d26, 4) == bytes.fromhex('009d019e')
    assert image.raw_ram(0x10000d2e, 12) == bytes.fromhex('802d34bf2c468024224600f0')
    assert image.raw_ram(0x10000d5e, 18) == bytes.fromhex(
        '0298d9f8103008f10108039043450399c7d8')
    assert image.raw_ram(0x10000d00, 10) == bytes.fromhex('d9f8202012f00102edd1')
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert struct.unpack_from('<I', stock, 0x20)[0] == 0


def test_rejects_changed_acquisition(image):
    changed = bytearray(image.data)
    changed[0x30000] = 0
    with pytest.raises(ValueError):
        BootImage(bytes(changed))
