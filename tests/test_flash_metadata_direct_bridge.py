"""Execute the linked SRAM bridge, not the unrelated experimental EP0 reader."""
import os
import struct
import subprocess
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                               UC_ARM_REG_PC)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def bridge(tmp_path_factory):
    directory = tmp_path_factory.mktemp('flash-direct')
    return build_bridge(directory, TT_FLASH_METADATA_EXPERIMENT='1')


def build_bridge(directory, **options):
    env = dict(os.environ, TT_BRIDGE_BUILD_DIR=str(directory),
               TT_FLASH_METADATA_EXPERIMENT='0', TT_TASK_SNAPSHOT_EXPERIMENT='0',
               TT_FLASH_PAGE_EXPERIMENT='0', TT_AHB_WORD_EXPERIMENT='0',
               TT_DSP_TX_EXPERIMENT='0', TT_SERVICE_WORD_EXPERIMENT='0',
               TT_CALLBACK_WORD_EXPERIMENT='0',
               TT_BRIDGE_COMPILE_ONLY='0')
    env.update(options)
    subprocess.run([str(ROOT/'tools/build_phase6_slot_bridge.sh')], env=env,
                   check=True, capture_output=True)
    symbols = subprocess.check_output(['llvm-nm', str(directory/'bridge.elf')], text=True)
    entry = next(int(row.split()[0], 16) for row in symbols.splitlines()
                 if row.split()[-1] == 'phase6_bridge')
    payload = (directory/'payload.bin').read_bytes()
    assert len(payload) <= 0x10018000 - 0x1001731c
    return entry, payload


@pytest.mark.parametrize('setup0,setup1,phase,admitted', [
    (0x002a69c0, 20 << 16, 1, True),
    (0x002a69c0, 19 << 16, 1, False),
    (0x002a69c0, 21 << 16, 1, False),
    (0x002a69c0, (20 << 16) | 1, 1, False),
    (0x002a6940, 20 << 16, 1, False),
    (0x002a69c0, 20 << 16, 2, False),
    (0x002a68c0, 20 << 16, 1, False),
    # This diagnostic replaces task snapshots; no reads of the old task table.
    (0x002869c0, 52 << 16, 1, False),
])
def test_linked_bridge_fixed_reads(bridge, setup0, setup1, phase, admitted):
    entry, payload = bridge
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_write(0x1001731c, payload)
    uc.mem_write(0x10007aa0, bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60, b'\x01')
    uc.mem_write(0x10007a9c, struct.pack('<I', 0xdeadbeef))
    out, actual, sp, stop = 0x10002001, 0x10002100, 0x10006000, 0x10001000
    uc.mem_write(out-1, b'\xa5'*22)
    uc.mem_write(actual, b'\xef\xbe')
    uc.mem_write(sp, struct.pack('<I', phase))
    reads, writes = [], []

    def memory(machine, access, address, size, value, user):
        if access == UC_MEM_READ:
            if not (0x1001731c <= address < 0x10018000 or
                    sp-256 <= address < sp+4):
                reads.append((address, size))
        else:
            assert (out <= address and address+size <= out+20 or
                    actual <= address and address+size <= actual+2 or
                    sp-256 <= address and address+size <= sp)
            if not sp-256 <= address < sp:
                writes.append((address, size))

    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    for register, value in [(UC_ARM_REG_R0, setup0), (UC_ARM_REG_R1, setup1),
                            (UC_ARM_REG_R2, out), (UC_ARM_REG_R3, actual),
                            (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, stop | 1)]:
        uc.reg_write(register, value)
    uc.emu_start(entry | 1, stop, count=5000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_R0) == int(admitted)
    if admitted:
        assert sorted(reads) == sorted([(0x10007aa0, 1), (0x10007aa1, 1),
            (0x10007aa2, 1), (0x10007aa4, 4), (0x10007a60, 1), (0x10007a9c, 4)])
        assert bytes(uc.mem_read(out, 20)) == b'FLS1'+bytes.fromhex('ef401300')+struct.pack('<III', 0x80000, 1, 0xdeadbeef)
        assert bytes(uc.mem_read(actual, 2)) == b'\x14\0'
    else:
        assert not reads and not writes
        assert bytes(uc.mem_read(actual, 2)) == b'\xef\xbe'
    assert bytes(uc.mem_read(out-1, 1)) == bytes(uc.mem_read(out+20, 1)) == b'\xa5'
