"""Pinned stock post-vendor path; transmit/stall routines are modeled spies.

In particular, nonzero != 1 is NOT a safe failure at the client boundary:
the task may prime before its later exact-success check.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

CONTEXT, BUFFER, SP = 0x100059c4, 0x10005a2e, 0x10007000
START, END, PRIME, STALL = 0x10012dde, 0x10012f64, 0x10011fd8, 0x10011e94


@pytest.mark.parametrize('result', [0, 1, 2, 0x7fffffff, 0xffffffff])
@pytest.mark.parametrize('requested', [0, 20])
@pytest.mark.parametrize('actual', [0, 20, 64, 65])
def test_prime_precedes_exact_success_check(result, requested, actual):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_write(START, raw(START, END-START))
    uc.mem_write(0x100127c8, raw(0x100127c8, 0x38))
    uc.mem_write(CONTEXT+0x128, struct.pack('<II', 0x002a69c0, requested << 16))
    uc.mem_write(CONTEXT+0x120, struct.pack('<IH', BUFFER, actual))
    uc.mem_write(SP+16, struct.pack('<I', result))
    calls = []
    def instruction(machine, address, size, user):
        if address not in (PRIME, STALL): return
        args = [machine.reg_read(r) for r in
                (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        assert args[:2] == [CONTEXT, 0x80]
        if address == PRIME:
            assert result != 0
            assert args[2:] == ([BUFFER, min(actual, 64)] if requested else [0, 0])
            # Model only the returned number of accepted bytes, no USB hardware.
            machine.reg_write(UC_ARM_REG_R0, args[3])
        calls.append(address)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.reg_write(UC_ARM_REG_R4, CONTEXT)
    uc.reg_write(UC_ARM_REG_SP, SP)
    uc.emu_start(START | 1, END, count=150)
    assert uc.reg_read(UC_ARM_REG_PC) == END
    assert uc.reg_read(UC_ARM_REG_SP) == SP
    assert calls == ([] if result == 0 else [PRIME]) + ([] if result == 1 else [STALL])
    pointer, remaining = struct.unpack('<IH', uc.mem_read(CONTEXT+0x120, 6))
    count = min(actual, 64) if result != 0 and requested else 0
    assert pointer == BUFFER + count
    assert remaining == (actual-count if result == 1 else 0)


def test_new_exports_are_pinned_to_original_image():
    raw = stock_bytes()
    directory = Path(__file__).resolve().parents[1]/'evidence/derived/firmware/phase6'
    for name in ['metadata-in-prime-raw.txt', 'metadata-task-vendor-prime-raw.txt',
                 'metadata-usb-constructor-raw.txt', 'metadata-lower-prologue-raw.txt']:
        for line in (directory/name).read_text().splitlines():
            address, rest = line.split(':', 1)
            values = []
            for token in rest.split():
                if len(token) != 2 or any(c not in '0123456789abcdef' for c in token): break
                values.append(int(token, 16))
            assert values
            assert raw(int(address, 16), len(values)) == bytes(values)
