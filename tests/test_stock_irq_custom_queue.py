"""Offline composition of raw stock IRQ and compiled custom queue callbacks.

Both submissions' attribution/exclusion is fixture-owned. This is not a safe
installed callback substitution: stock dTD mutation and ack remain in place.
Signal/wait are RTOS spies. Exercises preservation while another event is active.
"""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module')
def image():
    directory = combined('--with-completion')
    symbols = {}
    for line in subprocess.check_output(['llvm-nm', str(directory / 'ahb-state.elf')], text=True).splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[2]] = int(fields[0], 16)
    chunks = [(a, (directory / n).read_bytes()) for a, n in (
        (0x200035a0, 'event-code.bin'), (0x10089c84, 'completion-code.bin'),
        (0x20003cd4, 'completion-ingress.bin'))]
    return chunks, symbols


@pytest.mark.parametrize('active', [False, True])
@pytest.mark.parametrize('fault', [None, 'full', 'wake'])
def test_irq_queue_and_task_consumption(image, active, fault):
    chunks, symbols = image
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for address, size in ((0x10000000, 0x20000), (0x10080000, 0x10000),
                          (0x20000000, 0x4000), (0x2000d000, 0x1000), (0x40006000, 0x1000)):
        uc.mem_map(address, size)
    for address, data in chunks: uc.mem_write(address, data)
    raw = stock_bytes()
    uc.mem_write(0x100120b8, raw(0x100120b8, 0x76))
    uc.mem_write(0x10012300, raw(0x10012300, 8))
    controller, table = struct.unpack('<II', raw(0x10012300, 8))
    def put(address, *words): uc.mem_write(address, struct.pack('<' + 'I' * len(words), *words))
    def get(address, n=1): return struct.unpack('<' + 'I' * n, uc.mem_read(address, n * 4))
    ctx, sub, events, binding = 0x100059c4, 0x20003cac, 0x2000384c, 0x20003ccc
    put(table + 0xb0, ctx)
    for slot in (0x40, 0x44): put(table + slot, symbols['tt_probe_completion_ingress_entry'] | 1)
    put(table + 0x70, 0, 0)
    put(ctx + 0x148, 0x2000d000)
    put(sub, 1, 9, 2, 2, 9, 2, 2, 0)
    put(0x200023e8, 9)
    put(0x10004b68, 1); put(0x10004b58, 7)
    put(controller + 0x1bc, 0x10001)
    if active: put(events + 96, 1, 9, 1, 1)
    if fault == 'full':
        for i in range(8): put(events + 12 * i, i + 2, 9, 1)
        put(events + 108, 9, 0, 8, 0)
    trace = []
    def instruction(m, address, size, user):
        if address in (symbols['tt_stock_event_signal'] & ~1, symbols['tt_stock_event_wait'] & ~1):
            signal = address == symbols['tt_stock_event_signal'] & ~1
            assert m.reg_read(UC_ARM_REG_R0) == 0x10004b60
            trace.append(('signal' if signal else 'wait', get(events + 116)[0]))
            m.reg_write(UC_ARM_REG_R0, int(fault == 'wake') if signal else 0)
            m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))
    def write(m, access, address, size, value, user):
        if address == controller + 0x1bc:
            trace.append(('ack', value))
    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    uc.reg_write(UC_ARM_REG_SP, 0x10007000)
    uc.reg_write(UC_ARM_REG_PRIMASK, 1)
    uc.emu_start(0x100120b9, 0x1001212e, count=5000)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x1001212e
    assert [kind for kind, _ in trace] == ['signal', 'ack', 'signal', 'ack']
    assert [value for kind, value in trace if kind == 'ack'] == [1, 0x10000]
    assert get(0x10004b68) == (1,) and get(0x10004b58) == (7,)
    if fault:
        assert get(events + 120) == (1,) and get(sub + 28) == (1,)
        assert get(sub, 6) == (1, 9, 3, 2, 9, 2)
        assert get(events + 96, 3) == ((1, 9, 1) if active else (0, 0, 0))
        return
    assert get(events + 116) == (2,)
    assert get(binding, 2) == (1 + active, 2 + active)
    assert get(sub + 8) == get(sub + 20) == (3,)
    stop, record = 0x10001000, 0x10004e00
    def call(name, *args):
        # Internal retirement has no admission wrapper and requires the guard;
        # the event pump itself requires unmasked task entry.
        guarded = name == 'tt_probe_completion_retire'
        uc.reg_write(UC_ARM_REG_PRIMASK, int(guarded))
        uc.reg_write(UC_ARM_REG_SP, 0x10004dc0)
        uc.reg_write(UC_ARM_REG_LR, stop | 1)
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            uc.reg_write(reg, value)
        uc.emu_start(symbols[name] | 1, stop, count=4000)
        assert uc.reg_read(UC_ARM_REG_PC) == stop
        assert uc.reg_read(UC_ARM_REG_PRIMASK) == int(guarded)
        return uc.reg_read(UC_ARM_REG_R0)
    if active:
        assert call('tt_probe_event_next_arm', record, 0x200023e8) == 2
        assert get(events + 116) == (2,)
        assert call('tt_probe_event_finish_arm', 1) == 1
    for direction in (0, 1):
        assert call('tt_probe_event_next_arm', record, 0x200023e8) == 1
        assert get(record, 3) == (direction + 1 + active, 9, direction + 2)
        # Fixture owns quiescence; this is not permission inferred from IRQ.
        assert call('tt_probe_completion_retire', record, 1) == 1
    assert get(events + 116) == (0,) and get(binding, 2) == (0, 0)
    assert not any(kind == 'wait' for kind, _ in trace)
