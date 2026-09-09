"""Execute pinned stock IN wrapper/builder; register behavior is a fixture.

Characterizes why a masked call to stock transmit is not a bounded consumer.
Only memset is modeled; no claim about real controller/DMA interlocks.
"""
import struct
import sys
from collections import Counter
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

CTX, BUFFER, STACK, END = 0x100059c4, 0x10005a2e, 0x10007000, 0x10001000
DTD, QH = 0x2000d020, 0x2000c840  # endpoint-index 1: EP0 IN
PRIME, STATUS, PENDING = 0x400061b0, 0x400061b8, 0x400061ac


@pytest.mark.parametrize('mask', [0, 1])
@pytest.mark.parametrize('alignment', [0, 4])
@pytest.mark.parametrize('scenario', ['idle', 'descriptor-busy', 'prime-busy',
                                    'type-one', 'setup-after-idle'])
def test_stock_descriptor_and_prime_boundary(mask, alignment, scenario):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0x1000)
    uc.mem_map(0x2000c000, 0x2000)
    uc.mem_map(0x40006000, 0x1000)
    raw = stock_bytes()
    for address, size in [(0x100118e4, 0x12), (0x10011a74, 0xc0),
                          (0x10011fd8, 0x50)]:
        uc.mem_write(address, raw(address, size))
    def word(address, value): uc.mem_write(address, struct.pack('<I', value))
    word(CTX+0x148, 0x2000d000)
    word(CTX+0x14c, 0x2000c800)
    uc.mem_write(CTX+3, bytes([int(scenario == 'type-one')]))
    uc.mem_write(DTD, b'\xa5'*32)
    uc.mem_write(QH, b'\x5a'*64)
    word(STATUS, 0x10000 if scenario == 'descriptor-busy' else 0)
    # Unrelated pending prime bit exposes the wrapper's read/OR/write behavior.
    word(PRIME, 4)
    reads, writes, visits = [], [], Counter()
    memset_calls = []
    def instruction(machine, address, size, user):
        visits[address] += 1
        if address == 0x10011ab0 and scenario == 'setup-after-idle':
            word(PENDING, 1)  # hardware event can occur with PRIMASK set
        if address == 0x10080c58:
            args = [machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)]
            assert args == [DTD, 0, 32]
            memset_calls.append(args)
            machine.mem_write(DTD, bytes(32))
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
        if address == 0x10012014 and scenario not in ('prime-busy', 'type-one'):
            word(PRIME, 4)  # modeled hardware acknowledgement, not stock code
    def read(machine, access, address, size, value, user):
        if 0x40006000 <= address < 0x40007000: reads.append(address)
    def write(machine, access, address, size, value, user):
        if 0x40006000 <= address < 0x40007000:
            writes.append((address, size, value))
        else:
            assert (STACK+alignment-64 <= address and address+size <= STACK+alignment or
                    DTD <= address and address+size <= DTD+32 or
                    QH+8 <= address and address+size <= QH+16)
    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_READ, read)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    for reg, value in [(UC_ARM_REG_R0, CTX), (UC_ARM_REG_R1, 0x80),
                       (UC_ARM_REG_R2, BUFFER), (UC_ARM_REG_R3, 20),
                       (UC_ARM_REG_SP, STACK+alignment), (UC_ARM_REG_LR, END|1),
                       (UC_ARM_REG_PRIMASK, mask)]: uc.reg_write(reg, value)
    uc.emu_start(0x10011fd9, END, count=1500)
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    assert PENDING not in reads
    if scenario == 'descriptor-busy':
        assert visits[0x10011aa6] > 100
        assert not memset_calls and not writes
        assert bytes(uc.mem_read(DTD, 32)) == b'\xa5'*32
        assert bytes(uc.mem_read(QH, 64)) == b'\x5a'*64
        assert uc.reg_read(UC_ARM_REG_PC) != END
        return
    assert len(memset_calls) == 1
    assert writes == [(PRIME, 4, 0x10004)]
    assert struct.unpack('<8I', uc.mem_read(DTD, 32)) == (
        1, (20 << 16)|0x8080, BUFFER, 0x10006000, 0x10006000,
        0x10006000, 0x10006000, 0)
    assert struct.unpack('<II', uc.mem_read(QH+8, 8)) == (DTD, 0x5a5a5a1a)
    if scenario == 'prime-busy':
        assert visits[0x10012014] > 100
        assert uc.reg_read(UC_ARM_REG_PC) != END
    else:
        assert uc.reg_read(UC_ARM_REG_PC) == END
        assert uc.reg_read(UC_ARM_REG_SP) == STACK+alignment
        assert uc.reg_read(UC_ARM_REG_R0) == 20
        if scenario == 'type-one': assert visits[0x10012014] == 0
        if scenario == 'setup-after-idle':
            assert bytes(uc.mem_read(PENDING, 4)) == struct.pack('<I', 1)
