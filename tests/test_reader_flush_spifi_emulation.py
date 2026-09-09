"""Execute flash-linked helper with RAM state and modeled USB registers only."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_READ, UC_PROT_EXEC)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R4, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PRIMASK)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_flush_arm import build


@pytest.fixture(scope='module')
def code(tmp_path_factory):
    directory = build(tmp_path_factory.mktemp('spifi')/'linked', 'reader-flush-spifi-probe.ld')
    return (directory/'probe').read_bytes()


@pytest.mark.parametrize('direction', [0, 1])
@pytest.mark.parametrize('skew', [0, 4])
@pytest.mark.parametrize('scenario', ['idle', 'busy', 'wrong_task', 'owner_changed'])
def test_flash_helper_execution(code, direction, skew, scenario):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x20000000, 0x4000)
    uc.mem_map(0x2000D000, 0x1000)
    uc.mem_map(0x40006000, 0x1000)
    uc.mem_map(0x1402D000, 0x1000)
    uc.mem_write(0x1402D100, code)
    uc.mem_protect(0x1402D000, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(0x100168AC, bytes.fromhex('7047'))  # only stock sleep is stubbed
    def put(address, *values): uc.mem_write(address, struct.pack('<'+'I'*len(values), *values))
    def word(address): return struct.unpack('<I', uc.mem_read(address, 4))[0]
    put(0x10000008, 11)
    put(0x10007744, 3 if scenario == 'wrong_task' else 2)
    put(0x10004B5C, 2)
    put(0x200023E8, 8)
    put(0x20003CAC, 1, 7, 2, 2, 7, 2, 2, 0)
    serial = direction+1
    put(0x2000D694, 8, 10, 100, 2, 0, direction, 0,
        serial+1 if scenario == 'owner_changed' else serial, 7)
    original_owner = bytes(uc.mem_read(0x20003CAC, 32))
    writes, sleeps, returns = [], [], []
    sp = 0x10007000-skew
    def write(machine, access, address, size, value, user):
        if 0x40006000 <= address < 0x40007000:
            assert address == 0x400061B4 and size == 4
            assert machine.reg_read(UC_ARM_REG_PRIMASK) == 1
            writes.append(value)
        else:
            assert (sp-128 <= address and address+size <= sp or
                    0x2000D694 <= address and address+size <= 0x2000D6B8)
    def hook(machine, address, size, user):
        if address == 0x100168AC:
            assert machine.reg_read(UC_ARM_REG_PRIMASK) == 0
            assert machine.reg_read(UC_ARM_REG_R0) == 1
            sleeps.append(address)
        elif address == 0x10000000:
            returns.append(address)
            machine.emu_stop()
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    uc.hook_add(UC_HOOK_CODE, hook)
    def invoke():
        previous_returns = len(returns)
        uc.reg_write(UC_ARM_REG_R0, direction)
        uc.reg_write(UC_ARM_REG_R4, 0x44556677)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, 0x10000001)
        uc.emu_start(0x1402D101, 0, count=3000)
        assert len(returns) == previous_returns+1, 'helper exceeded instruction budget'
        assert uc.reg_read(UC_ARM_REG_SP) == sp
        assert uc.reg_read(UC_ARM_REG_R4) == 0x44556677
        assert uc.reg_read(UC_ARM_REG_PRIMASK) == 0
        assert bytes(uc.mem_read(0x20003CAC, 32)) == original_owner
        return uc.reg_read(UC_ARM_REG_R0)
    if scenario in ('wrong_task', 'owner_changed'):
        assert invoke() == 2
        assert not writes and not sleeps
        return
    assert invoke() == 0
    assert writes == [1 << (16*direction)] and len(sleeps) == 1
    put(0x400061B4, 0)
    put(0x400061B0, (1 << (16*direction)) if scenario == 'busy' else 0)
    assert invoke() == (0 if scenario == 'busy' else 1)
    assert word(0x2000D694+12) == 0  # two-step budget consumed
    assert writes == [1 << (16*direction)]
    assert len(sleeps) == (2 if scenario == 'busy' else 1)
    if scenario == 'busy':
        assert invoke() == 2  # exhausted attempt cannot yield forever
        assert len(sleeps) == 2
