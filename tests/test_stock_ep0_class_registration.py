"""Actual stock registration -> dispatcher -> class handler; transmit spy only."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('slot', [0, 7])
@pytest.mark.parametrize('setup_type', [0xa1, 0xc0])
@pytest.mark.parametrize('phase', [1, 3])
def test_registered_handler_is_synchronous_and_rejects_vendor(slot, setup_type, phase):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    for start, end in [(0x1000c218, 0x1000c36c), (0x1000c4de, 0x1000c4e8),
                       (0x1000c538, 0x1000c53c), (0x10013146, 0x1001316a),
                       (0x10012656, 0x100126a0), (0x100127c8, 0x10012800)]:
        uc.mem_write(start, raw(start, end-start))
    ctx, obj, sp, stop = 0x100059c4, 0x10006400, 0x10007000, 0x10001000
    def put(a, value): uc.mem_write(a, struct.pack('<I', value))
    put(obj, ctx)
    uc.mem_write(ctx+0x10c, bytes([slot]))
    # Execute the actual registration caller, including its literal load.
    uc.reg_write(UC_ARM_REG_R4, obj)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.emu_start(0x1000c4df, 0x1000c4e8, count=100)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x1000c4e8
    assert uc.reg_read(UC_ARM_REG_R0) == 1
    assert struct.unpack('<I', uc.mem_read(ctx+0xcc+4*slot, 4))[0] == 0x1000c219
    assert struct.unpack('<I', uc.mem_read(ctx+0xec+4*slot, 4))[0] == obj
    assert uc.mem_read(ctx+0x10c, 1) == bytes([slot+1])
    # Class current-frequency query; vendor control differs only by type here.
    uc.mem_write(ctx+0x128, struct.pack('<BBHHH', setup_type, 1, 0x100, 0x1000, 4))
    uc.mem_write(ctx+0x124, struct.pack('<H', 4))
    calls = []
    def hook(machine, address, size, user):
        if address == 0x10011fd8:
            args = [machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            assert args == [ctx, 0x80, ctx+0x6a, 4]
            assert bytes(machine.mem_read(ctx+0x6a, 4)) == struct.pack('<I', 48000)
            calls.append(address)
            machine.reg_write(UC_ARM_REG_R0, 4)
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_R0, ctx)
    uc.reg_write(UC_ARM_REG_R1, phase)
    uc.reg_write(UC_ARM_REG_LR, stop | 1)
    uc.emu_start(0x10012657, stop, count=1000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    handled = setup_type == 0xa1 and phase == 1
    assert uc.reg_read(UC_ARM_REG_R0) == int(handled)
    assert len(calls) == int(handled)


def test_exports_match_pinned_stock():
    raw = stock_bytes()
    directory = Path(__file__).resolve().parents[1] / 'evidence/derived/firmware/phase6'
    for name in ['ep0-extra-handler-raw.txt', 'ep0-extra-registration-raw.txt',
                 'ep0-dispatcher-raw.txt', 'ep0-register-handler-raw.txt']:
        for line in (directory/name).read_text().splitlines():
            address, rest = line.split(':', 1)
            data = []
            for token in rest.split():
                if len(token) != 2 or any(c not in '0123456789abcdef' for c in token): break
                data.append(int(token, 16))
            assert data and raw(int(address, 16), len(data)) == bytes(data)
