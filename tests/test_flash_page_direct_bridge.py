"""Isolated linked-code proof: no TT access and no mapped-mode concurrency proof."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_CONTROL)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_flash_metadata_direct_bridge import build_bridge


@pytest.fixture(scope='module')
def code(tmp_path_factory):
    return build_bridge(tmp_path_factory.mktemp('flash-page'), TT_FLASH_PAGE_EXPERIMENT='1')


@pytest.mark.parametrize('page,mode,capacity,length', [
    (0, 0x02000001, 524288, 24), (0x3000, 0x02000001, 524288, 24),
    (32767, 0x02000001, 524288, 24), (32768, 0x02000001, 524288, 24),
    (65535, 0x02000001, 524288, 24), (0, 0, 524288, 24),
    (0, 0x02000003, 524288, 24), (0, 0x02000011, 524288, 24),
    (0, 0x01000001, 524288, 24), (0, 0x02000004, 524288, 24),
    (0, 0x02000000, 524288, 24), (0, 0x02000021, 524288, 24),
    (0, 0x02000001, 0, 24), (0, 0x02000001, 1048576, 24),
    (0, 0x02000001, 524288, 23), (0, 0x02000001, 524288, 25),
])
@pytest.mark.parametrize('mask', [0, 1])
@pytest.mark.parametrize('control', [0, 1])
def test_exact_page_extent_and_rejection(code, page, mode, capacity, length, mask, control):
    entry, payload = code
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x14000000, 0x80000)
    uc.mem_map(0x40003000, 0x1000)
    uc.mem_write(0x1001731c, payload)
    uc.mem_write(0x4000301c, struct.pack('<I', mode))
    uc.mem_write(0x10007aa4, struct.pack('<I', capacity))
    if page < 32768:
        uc.mem_write(0x14000000+page*16, bytes(range(16)))
    out, actual, sp, stop = 0x10002001, 0x10002100, 0x10006000, 0x10001000
    uc.mem_write(out-1, b'\xa5'*26)
    uc.mem_write(actual, b'\xef\xbe')
    uc.mem_write(sp, struct.pack('<I', 1))
    flash_reads = []
    def memory(machine, access, address, size, value, user):
        if access == UC_MEM_READ:
            if address in (0x4000301c, 0x10007aa4) or 0x14000000 <= address < 0x14080000:
                assert machine.reg_read(UC_ARM_REG_PRIMASK) == 1
            if 0x14000000 <= address < 0x14080000:
                assert address+size <= 0x14080000
                flash_reads.append((address, size))
        else:
            assert (out <= address and address+size <= out+24 or
                    actual <= address and address+size <= actual+2 or
                    sp-256 <= address and address+size <= sp)
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    for reg, val in [(UC_ARM_REG_R0, 0x002b69c0), (UC_ARM_REG_R1, length<<16 | page),
                     (UC_ARM_REG_R2, out), (UC_ARM_REG_R3, actual),
                     (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, stop|1),
                     (UC_ARM_REG_PRIMASK, mask), (UC_ARM_REG_CONTROL, control)]:
        uc.reg_write(reg, val)
    uc.emu_start(entry|1, stop, count=5000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop and uc.reg_read(UC_ARM_REG_SP) == sp
    if control == 0:
        assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    selected = page < 32768 and length == 24
    accepted = selected and control == 0 and mode & 0xff000013 == 0x02000001 and capacity == 524288
    assert uc.reg_read(UC_ARM_REG_R0) == int(selected)
    if accepted:
        assert flash_reads == [(0x14000000+page*16+i, 1) for i in range(16)]
        assert bytes(uc.mem_read(out, 24)) == b'FRP1'+struct.pack('<I', page)+bytes(range(16))
    else:
        assert not flash_reads
        if selected and control == 0:
            assert bytes(uc.mem_read(out, 24)) == b'FRS1'+struct.pack('<II', mode, capacity)+b'\xa5'*12
        else:
            assert bytes(uc.mem_read(out, 24)) == b'\xa5'*24
    assert bytes(uc.mem_read(actual, 2)) == (b'\x18\0' if accepted else b'\x0c\0' if selected and control == 0 else b'\0\0' if selected else b'\xef\xbe')
    assert bytes(uc.mem_read(out-1, 1)) == bytes(uc.mem_read(out+24, 1)) == b'\xa5'
