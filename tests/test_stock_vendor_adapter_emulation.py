"""Execute pinned stock vendor adapter; client and prime routines are spies.

This proves call-site ABI/control flow, not USB DMA ownership or hardware I/O.
In particular wLength preinitialization is NOT evidence of buffer capacity.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                              UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5,
                              UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

ENTRY, CONTEXT, TABLE = 0x10012f70, 0x100059c4, 0x10004000
CLIENT, PRIME, STOP = 0x10000100, 0x10011f58, 0x10000000


@pytest.mark.parametrize('alignment', [0, 4])
@pytest.mark.parametrize('direction', [0x40, 0xc0])
@pytest.mark.parametrize('phase', [0, 1, 2, 3, 4, 14])
@pytest.mark.parametrize('result', [0, 1, 2, 0xffffffff])
def test_stock_callback_contract(alignment, direction, phase, result):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_write(ENTRY, raw(ENTRY, 0x90))
    sp = 0x10007000 + alignment
    setup0, setup1 = 0x002a6900 | direction, 20 << 16
    uc.mem_write(CONTEXT + 0x128, struct.pack('<II', setup0, setup1))
    uc.mem_write(CONTEXT + 0x150, struct.pack('<I', TABLE))
    uc.mem_write(TABLE + 0x38, struct.pack('<I', CLIENT | 1))
    uc.mem_write(CONTEXT + 0x118, struct.pack('<I', 0xdeadbeef))
    uc.mem_write(CONTEXT + 0x11c, b'\xa5\xa5')
    uc.mem_write(CONTEXT + 0x120, struct.pack('<I', 0xdeadbeef))
    uc.mem_write(CONTEXT + 0x124, b'\xa5\xa5')
    calls = []
    def run(machine, address, size, user):
        if address not in (CLIENT, PRIME):
            return
        args = [machine.reg_read(r) for r in
                (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        assert machine.reg_read(UC_ARM_REG_SP) == sp - 24
        if address == CLIENT:
            assert phase in (1, 2)
            actual, observed_phase = struct.unpack('<II', machine.mem_read(sp - 24, 8))
            offset = 0x124 if phase == 1 else 0x11c
            buffer = CONTEXT + (0x6a if phase == 1 else 0x2a)
            assert args == [CONTEXT, setup0, setup1, buffer]
            assert (actual, observed_phase) == (CONTEXT + offset, phase)
            # Stock overwrites actual with requested length BEFORE our client.
            assert bytes(machine.mem_read(actual, 2)) == b'\x14\x00'
            assert struct.unpack('<I', machine.mem_read(actual - 4, 4))[0] == buffer
            machine.mem_write(actual, b'\x07\x00')
        else:
            assert phase == 4
            assert args == ([CONTEXT, 0, 0xdeadbeef, 0] if direction == 0xc0 else
                            [CONTEXT, 0, CONTEXT + 0x2a, 20])
        calls.append(address)
        machine.reg_write(UC_ARM_REG_R0, result)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, run)
    for reg, value in [(UC_ARM_REG_R0, CONTEXT), (UC_ARM_REG_R1, phase),
                       (UC_ARM_REG_R4, 0x44444444), (UC_ARM_REG_R5, 0x55555555),
                       (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, STOP | 1)]:
        uc.reg_write(reg, value)
    uc.emu_start(ENTRY | 1, STOP, count=150)
    assert uc.reg_read(UC_ARM_REG_PC) == STOP
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_R4) == 0x44444444
    assert uc.reg_read(UC_ARM_REG_R5) == 0x55555555
    if phase in (1, 2):
        assert calls == [CLIENT]
        assert uc.reg_read(UC_ARM_REG_R0) == result
        offset = 0x124 if phase == 1 else 0x11c
        assert bytes(uc.mem_read(CONTEXT + offset, 2)) == b'\x07\x00'
    else:
        assert calls == ([PRIME] if phase == 4 else [])
        assert uc.reg_read(UC_ARM_REG_R0) == (1 if phase in (3, 4) else 0)
