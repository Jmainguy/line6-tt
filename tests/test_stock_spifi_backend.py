"""Pinned TT flash-driver paths; not authorization to invoke or reinitialize them."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT, stock_bytes
from scan_thumb_calls import branch_target


def test_raw_exports_match_stock():
    raw = stock_bytes()
    for name in ('spifi-driver', 'spifi-backend-init',
                 'spifi-backend-literals', 'spifi-flash-layer',
                 'spifi-object-accessor', 'spifi-object-registration',
                 'spifi-dispatch-init', 'spifi-context-adapters', 'spifi-stage-copy'):
        lines = (ROOT / f'evidence/derived/firmware/phase6/{name}-raw.txt').read_text().splitlines()
        assert lines
        for line in lines:
            match = re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ', line)
            assert match, line
            data = bytes.fromhex(match[2])
            assert raw(int(match[1], 16), len(data)) == data


def test_startup_objects_and_callback_tables():
    raw = stock_bytes()
    assert struct.unpack('<II', raw(0x100804B8, 8)) == (0x10007A40, 0x10007A80)
    for site, target in ((0x1008024C, 0x10010D50), (0x10080258, 0x10011090)):
        assert branch_target(site, *struct.unpack('<HH', raw(site, 4))) == target
    assert struct.unpack('<8I', raw(0x10010DCC, 32)) == (
        0x10010BCD, 0x10010C3D, 0x10010B41, 0x10010CB1,
        0x10010AB9, 0x10010A85, 0x10010AB3, 0x10010AAD)
    # Literal-pool order (not object-field order): erase, page write, mapped
    # read, ID pointer, capacity, erase geometry, page size. All Thumb-tagged.
    assert struct.unpack('<7I', raw(0x10011124, 28)) == (
        0x10010EF1, 0x10010F7F, 0x10010E8B, 0x10010E05,
        0x10010E01, 0x10010E09, 0x10010E1D)
    assert raw(0x100110A8, 2) == bytes.fromhex('e5 61')  # backend at +0x1c


def test_identification_and_capacity_are_cached_not_compile_time_identity():
    raw = stock_bytes()
    assert raw(0x1001115A, 10) == bytes.fromhex('9f 23 8d f8 00 30 9c 3b 06 93')
    assert raw(0x100110D0, 4) == bytes.fromhex('04 f1 20 01')  # ID at object+0x20
    assert raw(0x100110DC, 8) == bytes.fromhex('94 f8 20 30 ef 2b 18 d1')
    assert raw(0x100110EE, 14) == bytes.fromhex(
        '94 f8 22 30 01 22 12 fa 03 f3 28 46 63 62')
    assert raw(0x10010E00, 4) == bytes.fromhex('40 6a 70 47')  # capacity at +0x24
    # This is a location prediction, not a live read or claim about its value.
    assert 0x10007A80 + 0x20 == 0x10007AA0
    assert 0x10007A80 + 0x24 == 0x10007AA4


def test_programming_path_geometry_and_unbounded_controller_wait():
    raw = stock_bytes()
    assert raw(0x10010F06, 6) == bytes.fromhex('b3 b2 00 2b 34 d1')  # 64KiB alignment
    assert raw(0x10010F30, 6) == bytes.fromhex('d8 23 8d f8 04 30')
    assert raw(0x10010F98, 6) == bytes.fromhex('18 f0 ff 0f 38 d1')  # 256B alignment
    assert raw(0x10010FC2, 6) == bytes.fromhex('32 23 8d f8 04 30')
    assert raw(0x10010FD0, 4) == bytes.fromhex('4f f4 80 73')  # fixed 256B transfer
    # Low-level write tail polls CMD bit with no counter, sleep, or deadline.
    assert raw(0x10010C9C, 10) == bytes.fromhex('03 4b 18 68 10 f0 02 00 fa d1')
    assert raw(0x10010CAC, 4) == struct.pack('<I', 0x4000301C)


def test_updater_registration_keeps_flash_object_separate_from_image_table():
    raw = stock_bytes()
    assert raw(0x10080538, 8) == struct.pack('<II', 0x10007A80, 0x1001554C)
    assert raw(0x1008050E, 2) == bytes.fromhex('0a 22')  # ten image records
    assert branch_target(0x10080516, *struct.unpack('<HH', raw(0x10080516, 4))) == 0x10084EE8
    assert raw(0x10084F1C, 4) == struct.pack('<I', 0x10005350)
    assert raw(0x10084F02, 2) == bytes.fromhex('7e 60')  # flash at context+4
    assert raw(0x10084F08, 2) == bytes.fromhex('bd 60')  # table at context+8
    assert raw(0x10084F0E, 2) == bytes.fromhex('fc 60')  # count at context+12


def test_stage_copy_erase_and_page_footprints_are_not_payload_extents():
    raw = stock_bytes()
    # Header at sp+0x104; secondary length at header+0x28,
    # flash offset at header+0x30. Neither is an arbitrary RAM destination.
    assert raw(0x1008491C, 4) == bytes.fromhex('4b 9d 4d 9f')
    assert raw(0x10084950, 8) == bytes.fromhex('23 68 20 46 39 46 98 47')
    assert raw(0x1008495C, 10) == bytes.fromhex('57 44 ca eb 09 09 b9 f1 00 0f')
    assert raw(0x1008497C, 8) == bytes.fromhex('45 45 34 bf 2f 46 47 46')
    assert raw(0x100849BA, 10) == bytes.fromhex('63 68 20 46 01 a9 32 46 98 47')
    assert raw(0x10010E10, 4) == bytes.fromhex('4f f4 80 30')  # erase stride
    assert raw(0x10010E1C, 6) == bytes.fromhex('4f f4 80 70 70 47')  # page size
    # Size/address arithmetic witness for the current declared main secondary.
    base, size = 0x10000, 0x1D004
    assert base + size == 0x2D004
    assert base + ((size + 255) // 256) * 256 == 0x2D100
    assert base + ((size + 65535) // 65536) * 65536 == 0x30000
    # A four-byte last stream read still reaches the fixed-256-byte method.
    assert size % 256 == 4
