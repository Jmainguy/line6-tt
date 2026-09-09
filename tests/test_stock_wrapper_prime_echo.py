"""Execute stock wrapper PRIME suffixes, not descriptor creation or polling.

Corrections are emulator-only. Hardware clearing is modeled after the read;
these tests establish store values, not physical controller behavior.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_R6, UC_ARM_REG_PC

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('start,patch,end,literal', [
    (0x10011f80, 0x10011f8a, 0x10011f92, 0x10011fac),
    (0x10011ff6, 0x10012000, 0x10012008, 0x10012024),
])
@pytest.mark.parametrize('endpoint', list(range(6)) + list(range(0x80, 0x86)))
@pytest.mark.parametrize('readback', [0, 1, 0x10000, 0x80000, 0x3f003f])
@pytest.mark.parametrize('patched', [False, True])
def test_wrapper_prime_store(start, patch, end, literal, endpoint, readback, patched):
    raw = stock_bytes()
    assert raw(patch, 4) == bytes.fromhex('46ea0202')
    assert raw(literal, 4) == struct.pack('<I', 0x40006000)
    selected = 1 << ((endpoint & 7) + (16 if endpoint & 0x80 else 0))
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x40006000, 0x1000)
    uc.mem_write(start, raw(start, end - start))
    uc.mem_write(literal, raw(literal, 4))
    if patched:
        # mov r2,r6; nop: keep width and flags, discard unrelated readback.
        uc.mem_write(patch, bytes.fromhex('324600bf'))
    uc.mem_write(0x400061b0, struct.pack('<I', readback))
    uc.reg_write(UC_ARM_REG_R0, 0x10006000)
    uc.reg_write(UC_ARM_REG_R4, endpoint)
    uc.reg_write(UC_ARM_REG_R6, selected)
    cleared, writes = [], []

    def instruction(m, address, size, user):
        if address == patch:
            m.mem_write(0x400061b0, bytes(4))
            cleared.append(address)

    def write(m, access, address, size, value, user):
        assert address == 0x400061b0 and size == 4
        writes.append(value)

    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    uc.emu_start(start | 1, end, count=20)
    assert uc.reg_read(UC_ARM_REG_PC) == end
    assert cleared == [patch]
    assert writes == [selected if patched else selected | readback]
    assert uc.reg_read(UC_ARM_REG_R0) == endpoint
