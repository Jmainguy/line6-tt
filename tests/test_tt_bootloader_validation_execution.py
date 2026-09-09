"""Execute acquired TT validator and CRC code, modeling only stream reads."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from tt_bootloader_map import BootImage
from amplifi_firmware import validate_image


def run_validator(change=None, flash_corrupt=False, fail_read=None):
    boot = BootImage((ROOT/'evidence/acquisitions/u6-20260831/u6-first.bin').read_bytes())
    stream = bytearray((ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    validate_image(stream)
    if change:
        change(stream)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x14000000, 0x80000)
    uc.mem_write(0x14000000, boot.data)
    uc.mem_write(boot.destination, boot.raw_ram(boot.destination, boot.end-boot.destination))
    if flash_corrupt:
        uc.mem_write(0x14010000, bytes([boot.data[0x10000] ^ 1]))
    obj, table, flag, header = 0x10000400, 0x10000420, 0x10005000, 0x10005010
    sp, stop, read = 0x10007000, 0x10004000, 0x10004100
    uc.mem_write(obj, struct.pack('<I', table))
    uc.mem_write(table, struct.pack('<I', read | 1))
    uc.mem_write(read, bytes.fromhex('7047'))
    uc.mem_write(flag, b'\xff'*4)
    position, calls = 0, []

    def hook(machine, address, size, user):
        nonlocal position
        if address != read:
            return
        assert machine.reg_read(UC_ARM_REG_R0) == obj
        dest, length = machine.reg_read(UC_ARM_REG_R1), machine.reg_read(UC_ARM_REG_R2)
        calls.append((position, length))
        assert sp-256 <= dest and dest+length <= sp
        if fail_read == len(calls):
            machine.reg_write(UC_ARM_REG_R0, 0xfffffff9)
        else:
            assert position+length <= len(stream)
            machine.mem_write(dest, bytes(stream[position:position+length]))
            position += length
            machine.reg_write(UC_ARM_REG_R0, 0)

    uc.hook_add(UC_HOOK_CODE, hook)
    for reg, value in [(UC_ARM_REG_R0,obj), (UC_ARM_REG_R1,flag), (UC_ARM_REG_R2,header),
                       (UC_ARM_REG_SP,sp), (UC_ARM_REG_LR,stop|1)]:
        uc.reg_write(reg,value)
    uc.emu_start(0x10000fb9, stop, count=20000000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    return uc.reg_read(UC_ARM_REG_R0), struct.unpack('<I',uc.mem_read(flag,4))[0], calls


@pytest.mark.parametrize('count', [3, 4, 5])
def test_validator_accepts_count_without_inspecting_descriptors(count):
    # Count is outside primary CRC. This proves admission only, not that the
    # unchanged three-descriptor body is valid for a four/five-descriptor load.
    result, valid, calls = run_validator(lambda b: struct.pack_into('<I', b, 0x10, count))
    assert (result, valid) == (0, 1)
    assert calls[0] == (0, 0x34)
    assert sum(n for _, n in calls) == 0x17e08


@pytest.mark.parametrize('offset', [0, 8, 0x0c, 0x40, 0x24])
def test_validator_rejects_bad_magic_version_or_crc(offset):
    def change(b):
        b[offset] ^= 1
    assert run_validator(change)[:2] == (0, 0)


def test_secondary_crc_reads_physical_flash_not_stream_tail():
    def tail_change(b):
        b[-1] ^= 1
    assert run_validator(tail_change)[:2] == (0, 1)
    assert run_validator(flash_corrupt=True)[:2] == (0, 0)


def test_transport_error_is_distinct_from_invalid_image():
    assert run_validator(fail_read=2)[:2] == (0xfffffff9, 0)


@pytest.mark.parametrize('length', [24, 25, 0x8edc])
def test_actual_handoff_builds_argument_vector_or_halts(length):
    boot = BootImage((ROOT/'evidence/acquisitions/u6-20260831/u6-first.bin').read_bytes())
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x14000000, 0x80000)
    uc.mem_write(0x14000000, boot.data)
    uc.mem_write(boot.destination, boot.raw_ram(boot.destination, boot.end-boot.destination))
    base, entry, sp = 0x10005000, 0x10009000, 0x10007000
    uc.mem_write(base-4, b'\xa5'*32)
    for reg, value in [(UC_ARM_REG_R0,entry|1), (UC_ARM_REG_R1,base),
                       (UC_ARM_REG_R2,length), (UC_ARM_REG_SP,sp)]:
        uc.reg_write(reg,value)
    uc.emu_start(0x14000249, entry, count=100)
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == 1
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    if length <= 24:
        assert uc.reg_read(UC_ARM_REG_PC) == 0x1400027a
        assert bytes(uc.mem_read(base-4,32)) == b'\xa5'*32
    else:
        assert uc.reg_read(UC_ARM_REG_PC) == entry
        assert uc.reg_read(UC_ARM_REG_R0) == 3
        assert uc.reg_read(UC_ARM_REG_R1) == entry|1
        expected = [base+12, base+16, base+20,
                    struct.unpack_from('<I',boot.data,0x240)[0],
                    0x14000244, struct.unpack('<I',boot.raw_ram(0x10001554,4))[0]]
        assert list(struct.unpack('<6I',uc.mem_read(base,24))) == expected
        assert bytes(uc.mem_read(base-4,4)) == bytes(uc.mem_read(base+24,4)) == b'\xa5'*4
