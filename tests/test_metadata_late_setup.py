"""Counterexample test: current hook does not cover late SETUP before prime.

Task/callback/custom instructions are real. Event injection and transmit/stall
are modeled; this is not a physical timing or controller-interlock claim.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR,
    UC_ARM_REG_PRIMASK)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from test_reader_cancel_combined import combined

CONTEXT, OUT, EPOCH, PENDING = 0x100059c4, 0x10005a2e, 0x200023e8, 0x400061ac
START, END, PRIME, STALL = 0x10012dd6, 0x10012f64, 0x10011fd8, 0x10011e94


@pytest.fixture(scope='module')
def hooked_image():
    linked = combined('--with-ram-metadata-hook')
    sections = []
    for address, name in [(0x1000b97c, 'ahb-hook.bin'), (0x1001731c, 'ahb-code.bin'),
        (0x20002400, 'ahb-experimental-code.bin'), (0x10089ef0, 'metadata-adapter.bin'),
        (0x10089f78, 'metadata-entry.bin'), (0x10089fb0, 'metadata-branch.bin'),
        (0x20003f2c, 'flash-metadata.bin'), (0x20003f98, 'metadata-lower.bin'),
        (0x2000d6b8, 'metadata-guard.bin'), (0x2000d790, 'metadata-result.bin')]:
        sections.append((address, (linked/name).read_bytes()))
    return sections


@pytest.mark.parametrize('alignment', [0, 4])
@pytest.mark.parametrize('event', ['pending', 'epoch', 'both'])
@pytest.mark.parametrize('site', [None, START, 0x1000b9a8, 0x10012ff2, 0x10012df6])
def test_late_setup_currently_reaches_transmit(hooked_image, alignment, event, site):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    for page in (0x10089000, 0x20002000, 0x20003000, 0x2000d000, 0x40006000):
        uc.mem_map(page, 0x1000)
    for start, size in [(START, END-START), (0x10012f70, 0x90),
                        (0x1000b8fc, 0xcc), (0x100127c8, 0x38)]:
        uc.mem_write(start, raw(start, size))
    for address, binary in hooked_image:
        uc.mem_write(address, binary)
    setup0, setup1 = 0x002a69c0, 20 << 16
    uc.mem_write(CONTEXT+0x128, struct.pack('<II', setup0, setup1))
    uc.mem_write(CONTEXT+0x150, struct.pack('<I', 0x10004000))
    uc.mem_write(0x10004038, struct.pack('<I', 0x1000b8fd))
    uc.mem_write(EPOCH, struct.pack('<4I', 2, 2, setup0, setup1))
    uc.mem_write(PENDING, bytes(4))
    uc.mem_write(OUT, b'\xa5'*20)
    uc.mem_write(0x10007aa0, bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60, b'\x01')
    uc.mem_write(0x10007a9c, struct.pack('<I', 0xdeadbeef))
    calls, injected, at_transmit = [], [], []
    def instruction(machine, address, size, user):
        if site is not None and address == site and not injected:
            # Epoch update models an ordinary interrupt at an unmasked site;
            # pending models hardware status. No USB register is cleared here.
            assert machine.reg_read(UC_ARM_REG_PRIMASK) == 0
            if event in ('pending', 'both'):
                machine.mem_write(PENDING, struct.pack('<I', 1))
            if event in ('epoch', 'both'):
                machine.mem_write(EPOCH, struct.pack('<I', 3))
            injected.append(address)
        if address not in (PRIME, STALL): return
        assert machine.reg_read(UC_ARM_REG_R0) == CONTEXT
        assert machine.reg_read(UC_ARM_REG_R1) == 0x80
        if address == PRIME:
            assert machine.reg_read(UC_ARM_REG_R2) == OUT
            assert machine.reg_read(UC_ARM_REG_R3) == 20
            at_transmit.append((struct.unpack('<I', machine.mem_read(EPOCH, 4))[0],
                                struct.unpack('<I', machine.mem_read(PENDING, 4))[0]))
            assert bytes(machine.mem_read(OUT, 20)) == b'FLS1'+bytes.fromhex('ef401300')+struct.pack('<III', 0x80000, 1, 0xdeadbeef)
            machine.reg_write(UC_ARM_REG_R0, 20)
        calls.append(address)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, instruction)
    sp = 0x10007000 + alignment
    uc.reg_write(UC_ARM_REG_R4, CONTEXT)
    uc.reg_write(UC_ARM_REG_R3, 0x10012f71)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_PRIMASK, 0)
    uc.emu_start(START | 1, END, count=1200)
    assert uc.reg_read(UC_ARM_REG_PC) == END
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == 0
    assert injected == ([] if site is None else [site])
    if site == START:
        assert calls == [STALL] and not at_transmit
        assert bytes(uc.mem_read(OUT, 20)) == b'\xa5'*20
    else:
        # Characterization of the open gate, NOT an assertion of safe behavior.
        assert calls == [PRIME]
        assert at_transmit == [(3 if site is not None and event in ('epoch','both') else 2,
                                1 if site is not None and event in ('pending','both') else 0)]
    assert bytes(uc.mem_read(CONTEXT+0x124, 2)) == bytes(2)
