"""Actual ARM retirement adapter; independent exclusion is fixture-owned."""
import struct
import subprocess
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def code(tmp_path_factory):
    return build_retire(tmp_path_factory.mktemp('cancel-retire-arm'))

@pytest.fixture(scope='module')
def private_code(tmp_path_factory):
    return build_retire(tmp_path_factory.mktemp('cancel-private-arm'),True)

def build_retire(directory,private=False,lease_guard=False):
    outputs = []
    for name in ('one', 'two'):
        obj, elf, binary = [directory / (name + suffix) for suffix in ('.o', '.elf', '.bin')]
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3', '-mthumb',
                        '-Oz', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
                        '-mno-unaligned-access', '-fstack-usage', '-Wall', '-Wextra', '-Werror',
                        *(['-DTT_TASK_PRIVATE_EVENT'] if private else []),
                        *(['-DTT_CANCEL_LEASE_GUARD'] if lease_guard else []),
                        '-c', str(ROOT / 'tests/metadata_cancel_retire_arm_probe.c'), '-o', str(obj)], check=True)
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
                        str(ROOT / 'tests/metadata-cancel-retire-probe.ld'), str(obj), '-o', str(elf)], check=True)
        assert not subprocess.check_output(['llvm-nm', '--undefined-only', str(elf)], text=True).strip()
        subprocess.run(['llvm-objcopy', '--dump-section', '.text=' + str(binary), str(elf)], check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0] == outputs[1]
    print('retirement ARM bytes:', len(outputs[0]))
    return outputs[0]


@pytest.mark.parametrize('fault', [None, 'permission', 'truthy', 'context', 'status',
    'task', 'range', 'mask', 'handler', 'privilege', 'basepri', 'faultmask',
    'prime', 'flush', 'active', 'complete', 'event', 'owner', 'epoch', 'binding',
    'record_serial', 'record_epoch', 'record_malformed'])
@pytest.mark.parametrize('capture', [False, True])
def test_retirement(code, fault, capture):
    execute_retirement(code,fault,capture)

def execute_retirement(code,fault,capture,private=False,addresses=None,entry=0x1402ec00):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for address, size in ((0x10000000, 0x20000), (0x20000000, 0x4000),
                          (0x2000d000, 0x1000), (0x1402d000, 0x3000), (0x40006000, 0x1000)):
        uc.mem_map(address, size)
    chunks = code if isinstance(code, dict) else {0x1402ec00: code}
    for address, data in chunks.items(): uc.mem_write(address, data)
    def put(address, *words):
        uc.mem_write(address, struct.pack('<' + 'I' * len(words), *words))
    epoch_address, sub, events, binding = addresses or (0x200023e8, 0x20003cac, 0x2000384c, 0x20003ccc)
    put(0x10007744, 16 if fault == 'range' else 4 if fault == 'task' else 3)
    put(0x10004b5c, 3)
    put(0x20003ff8, 9, 0)
    put(0x2000d48c,0 if fault=='lease_idle' else 3 if fault=='lease_failed' else 4,
        10 if fault=='lease_epoch' else 9)
    put(0x2000d4cc,1 if fault=='stock_writer' else 0xffffffff if fault=='stock_saturated' else 0)
    lease_before=bytes(uc.mem_read(0x2000d48c,68))
    put(epoch_address, 11 if fault == 'epoch' else 10)
    put(sub, 0, 0, 0, 1, 9, 3, 1, 0)
    put(events + 96, 2 if fault == 'event' else 1, 9, 3, 2 if fault == 'event' else 1, 0, 0, 0)
    put(binding, 0, 0 if fault == 'binding' else 1)
    put(0x10017fd0, 1, 9, 101, 10, 1, 2)
    put(0x2000d694, 10, 101, 10, 2, 1, 1, 1, 2 if fault == 'owner' else 1, 9)
    put(0x2000d480, *( (1, 9, 0x8040) if capture else (0, 0, 0)))
    if fault == 'record_serial': put(0x2000d480, 2, 9, 0x8040)
    if fault == 'record_epoch': put(0x2000d480, 1, 8, 0x8040)
    if fault == 'record_malformed': put(0x2000d480, 0, 0, 0x8040)
    for offset, name in ((0x1b0, 'prime'), (0x1b4, 'flush'), (0x1b8, 'active'), (0x1bc, 'complete')):
        put(0x40006000 + offset, 1 | (0x10000 if fault == name else 0))
    sp, stop = 0x10004e20, 0x10001020
    if private:
        put(0x10004e5c,2 if fault=='private_serial' else 1,
            10 if fault=='private_epoch' else 9,2 if fault=='private_code' else 3)
    put(sp, 0 if fault == 'permission' else 2 if fault == 'truthy' else 1)
    regs = {UC_ARM_REG_R0: 2 if fault == 'status' else 1,
            UC_ARM_REG_R1: 0 if fault == 'context' else 0x100059c4,
            UC_ARM_REG_R2: 1, UC_ARM_REG_R3: 9, UC_ARM_REG_SP: sp, UC_ARM_REG_LR: stop | 1,
            UC_ARM_REG_PRIMASK: int(fault == 'mask'), UC_ARM_REG_IPSR: 16 if fault == 'handler' else 0,
            UC_ARM_REG_CONTROL: int(fault == 'privilege'), UC_ARM_REG_BASEPRI: 128 if fault == 'basepri' else 0,
            UC_ARM_REG_FAULTMASK: int(fault == 'faultmask')}
    for reg, value in regs.items(): uc.reg_write(reg, value)
    def snapshot():
        return tuple(bytes(uc.mem_read(a, n)) for a, n in ((sub, 32), (events, 124), (binding, 8)))
    private_ranges = ((0x2000d694, 36), (0x10017fd0, 24), (0x2000d480, 12))
    if private:private_ranges+=((0x10004e5c,12),)
    def private_snapshot():
        return tuple(bytes(uc.mem_read(a, n)) for a, n in private_ranges)
    before, private_before = snapshot(), private_snapshot()
    reads, writes = [], []
    def memory(m, access, address, size, value, user):
        if user == 'write' and not sp - 256 <= address < sp:
            allowed = ((sub, 32), (events, 124), (binding, 8)) + private_ranges
            assert any(a <= address and address + size <= a + n for a, n in allowed)
            assert m.reg_read(UC_ARM_REG_PRIMASK) == 1
        if 0x40006000 <= address < 0x40007000:
            assert m.reg_read(UC_ARM_REG_PRIMASK) == 1
            (reads if user == 'read' else writes).append(address)
    uc.hook_add(UC_HOOK_MEM_READ, memory, 'read')
    uc.hook_add(UC_HOOK_MEM_WRITE, memory, 'write')
    uc.emu_start(entry|1, stop, count=2000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == int(fault == 'mask')
    assert not writes
    assert bytes(uc.mem_read(0x2000d48c,68))==lease_before
    assert uc.reg_read(UC_ARM_REG_R0) == int(fault is None)
    if fault:
        assert snapshot() == before
        assert private_snapshot() == private_before
    else:
        assert private_snapshot() == tuple(bytes(n) for _, n in private_ranges)
        assert bytes(uc.mem_read(sub + 12, 12)) == bytes(12)
        assert bytes(uc.mem_read(events + 96, 12)) == bytes(12)
        assert bytes(uc.mem_read(binding + 4, 4)) == bytes(4)
    expected_reads = [] if fault in ('permission', 'truthy', 'context', 'status', 'task', 'range',
        'mask', 'handler', 'privilege', 'basepri', 'faultmask',
        'private_serial','private_epoch','private_code','lease_idle','lease_failed',
        'lease_epoch','stock_writer','stock_saturated') else [0x400061b0, 0x400061b4, 0x400061b8, 0x400061bc]
    assert reads == expected_reads

@pytest.mark.parametrize('fault',[None,'permission','truthy','context','status','task','range',
    'mask','handler','privilege','basepri','faultmask','prime','flush','active','complete',
    'event','owner','epoch','binding','record_serial','record_epoch','record_malformed',
    'private_serial','private_epoch','private_code'])
@pytest.mark.parametrize('capture',[False,True])
def test_private_cancellation(private_code,fault,capture):
    execute_retirement(private_code,fault,capture,private=True)

@pytest.fixture(scope='module')
def guarded_private_code(tmp_path_factory):
    return build_retire(tmp_path_factory.mktemp('cancel-private-lease'),True,True)

@pytest.mark.parametrize('fault',[None,'permission','truthy','context','status','task','range',
    'mask','handler','privilege','basepri','faultmask','prime','flush','active','complete',
    'event','owner','epoch','binding','record_serial','record_epoch','record_malformed',
    'private_serial','private_epoch','private_code','lease_idle','lease_failed','lease_epoch',
    'stock_writer','stock_saturated'])
@pytest.mark.parametrize('capture',[False,True])
def test_private_cancellation_lease_veto(guarded_private_code,fault,capture):
    execute_retirement(guarded_private_code,fault,capture,private=True)
