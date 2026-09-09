"""Execute stock post-send collection/root replacement, with modeled leaves.

This tests a bounded block, not the whole caller or a live DSP exchange.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('old_root', [0, 0x10004368])
@pytest.mark.parametrize('new_root', [0, 0x10004368, 0x10004388])
@pytest.mark.parametrize('collector_result', [-7, 0])
def test_root_replacement_order_and_allocation_failure(old_root, new_root, collector_result):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0xa000)
    start, stop = 0x10083356, 0x10083392
    uc.mem_write(start, stock_bytes()(start, stop - start))
    context, sp, token, peer = 0x10003f60, 0x10006000, 0x1234, 0x314000
    root_field = context + 0x250
    uc.mem_write(root_field, struct.pack('<I', old_root))
    uc.mem_write(sp + 12, struct.pack('<I', peer))
    events, writes = [], []

    def root():
        return struct.unpack('<I', uc.mem_read(root_field, 4))[0]

    def code(machine, address, size, user):
        if address not in (0x100823cc, 0x10081f1a, 0x10081db4):
            return
        # The old pointer remains published throughout modeled teardown/allocation.
        assert root() == old_root
        r0, r1, r2 = (machine.reg_read(r) for r in
                      (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if address == 0x100823cc:
            assert (r0, r1) == (context, token)
            events.append('collect')
            result = collector_result
        elif address == 0x10081f1a:
            assert r0 == old_root != 0
            events.append('destroy')
            result = 0
        else:
            assert (r0, r1, r2) == (context, 0, peer)
            events.append('allocate')
            result = new_root
        machine.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    def write(machine, access, address, size, value, user):
        assert (address, size) == (root_field, 4)
        writes.append(value)

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    for register, value in ((UC_ARM_REG_R4, context), (UC_ARM_REG_R5, token),
                            (UC_ARM_REG_SP, sp)):
        uc.reg_write(register, value)
    uc.emu_start(start | 1, stop, count=1000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    if collector_result < 0:
        assert events == ['collect'] and writes == [] and root() == old_root
        expected = collector_result
    else:
        assert events == ['collect'] + (['destroy'] if old_root else []) + ['allocate']
        assert writes == [new_root] and root() == new_root
        expected = 0 if new_root else -9
    assert uc.reg_read(UC_ARM_REG_R7) == expected & 0xffffffff
