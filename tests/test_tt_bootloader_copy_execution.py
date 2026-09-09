"""Actual TT descriptor/copy instructions; synthetic stream, no boot or USB."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from tt_bootloader_map import BootImage


def execute(lengths, fail_read=None):
    boot = BootImage((ROOT/'evidence/acquisitions/u6-20260831/u6-first.bin').read_bytes())
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_write(boot.destination, boot.raw_ram(boot.destination, boot.end-boot.destination))
    obj, vtable, header, sp, stop = 0x10000400, 0x10000420, 0x10005000, 0x10007000, 0x10004000
    read, seek = 0x10004100, 0x10004110
    uc.mem_write(read, bytes.fromhex('7047'))
    uc.mem_write(seek, bytes.fromhex('7047'))
    uc.mem_write(obj, struct.pack('<I', vtable))
    uc.mem_write(vtable, struct.pack('<III', read|1, 0, seek|1))
    uc.mem_write(header+0x10, struct.pack('<I', len(lengths)))
    # Header flags remain zero: untransformed branch only.
    stream = bytearray(0x34 + len(lengths)*0x400 + 128)
    regions = []
    for index, length in enumerate(lengths):
        descriptor = 0x34 + index*0x400
        destination = 0x10008000 + index*0x1000
        expected = bytes((index*31+i) & 255 for i in range(length))
        struct.pack_into('<III', stream, descriptor, length, destination, descriptor+0x400)
        stream[descriptor+12:descriptor+12+length] = expected
        regions.append((destination, expected))
        uc.mem_write(destination-1, b'\xa5'*(length+2))
    position, reads, seeks = 0, [], []
    def code(machine, address, size, user):
        nonlocal position
        if address not in (read, seek):
            return
        r0, r1, r2 = [machine.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
        assert r0 == obj
        if address == seek:
            position = r1
            seeks.append(position)
            machine.reg_write(UC_ARM_REG_R0, 0)
        else:
            reads.append((position, r2))
            assert position+r2 <= len(stream)
            if fail_read == len(reads):
                machine.reg_write(UC_ARM_REG_R0, 0xfffffff9)
            else:
                machine.mem_write(r1, bytes(stream[position:position+r2]))
                position += r2
                machine.reg_write(UC_ARM_REG_R0, 0)
    def write(machine, access, address, size, value, user):
        assert (sp-256 <= address and address+size <= sp or
                any(base <= address and address+size <= base+len(data) for base, data in regions))
    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    for reg, value in [(UC_ARM_REG_R0,obj), (UC_ARM_REG_R1,header),
                       (UC_ARM_REG_SP,sp), (UC_ARM_REG_LR,stop|1)]:
        uc.reg_write(reg,value)
    uc.emu_start(0x10000ccd, stop, count=200000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    for base,data in regions:
        assert bytes(uc.mem_read(base-1,1)) == bytes(uc.mem_read(base+len(data),1)) == b'\xa5'
    return uc, regions, reads, seeks


@pytest.mark.parametrize('lengths', [[], [1], [3,127,129], [0,4,128,257], [1,2,3,4,255]])
def test_actual_count_and_byte_exact_copy(lengths):
    uc, regions, reads, seeks = execute(lengths)
    assert uc.reg_read(UC_ARM_REG_R0) == 0
    assert seeks == [0x34+i*0x400 for i in range(len(lengths))]
    for base, expected in regions:
        assert bytes(uc.mem_read(base,len(expected))) == expected
    # Source transport reads a full 128 even for a short final destination copy.
    assert [size for _,size in reads].count(12) == len(lengths)
    assert [size for _,size in reads].count(128) == sum((n+127)//128 for n in lengths)


def test_read_failure_stops_without_rolling_back_prior_element():
    uc, regions, reads, seeks = execute([1,129,3,4], fail_read=4)
    assert uc.reg_read(UC_ARM_REG_R0) == 0xfffffff9
    assert len(reads) == 4 and len(seeks) == 2
    assert bytes(uc.mem_read(regions[0][0],1)) == regions[0][1]
    assert bytes(uc.mem_read(regions[1][0],129)) == b'\xa5'*129
