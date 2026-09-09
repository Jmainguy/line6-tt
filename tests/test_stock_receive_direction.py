"""Raw caller direction guards; wrapper/cleanup destinations are spies.

Proves selected endpoint arguments, not cleanup side effects or indirect
caller completeness. Stock PRIME echo is a separate known interaction.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'tools'))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import scan


def test_receive_and_builder_direct_inventory():
    stock = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    hits = scan(stock, {0x10011a74, 0x10011f58}, include_tail=True, include_secondary=True)
    assert [(h['address'], h['target']) for h in hits['candidates']] == [
        (0x10011f6c, 0x10011a74), (0x10011fec, 0x10011a74),
        (0x10012e6a, 0x10011f58), (0x10012f9e, 0x10011f58), (0x10013204, 0x10011f58)]


@pytest.mark.parametrize('path', ['task', 'vendor', 'api'])
@pytest.mark.parametrize('endpoint', [0, 0x80, 3, 0x83])
@pytest.mark.parametrize('length', [0, 20, 64, 65])
def test_receive_callers_select_out_only(path, endpoint, length):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    raw = stock_bytes()
    for address, size in [(0x10012e4a, 0x24), (0x10012f70, 0x32),
                          (0x100131bc, 0x50), (0x10013078, 0x18)]:
        uc.mem_write(address, raw(address, size))
    ctx, buffer, stop, stack = 0x100059c4, 0x10005a2e, 0x10001000, 0x10007000
    def put(address, value): uc.mem_write(address, struct.pack('<I', value))
    uc.mem_write(ctx, bytes([1, 1]))
    put(ctx + 0x118, buffer)
    uc.mem_write(ctx + 0x11c, struct.pack('<H', length))
    put(ctx + 0x128, endpoint)
    uc.mem_write(ctx + 0x12e, struct.pack('<H', length))
    index = (endpoint & 15) * 2 + bool(endpoint & 0x80)
    uc.mem_write(ctx + 0xe + index * 2, struct.pack('<H', 64))
    for reg, value in [(UC_ARM_REG_R0, ctx), (UC_ARM_REG_R4, ctx),
                       (UC_ARM_REG_R1, 4 if path == 'vendor' else endpoint),
                       (UC_ARM_REG_R2, buffer), (UC_ARM_REG_R3, length if path == 'api' else 0),
                       (UC_ARM_REG_SP, stack), (UC_ARM_REG_LR, stop | 1)]:
        uc.reg_write(reg, value)
    calls, cleanup = [], []
    def instruction(m, address, size, user):
        if address == 0x10011f58:
            calls.append(tuple(m.reg_read(r) for r in
                               (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)))
            m.emu_stop()
        elif address == 0x10013090:
            cleanup.append(m.reg_read(UC_ARM_REG_R1))
            m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, instruction)
    entry = {'task': 0x10012e4a, 'vendor': 0x10012f70, 'api': 0x100131bc}[path]
    uc.emu_start(entry | 1, stop, count=200)
    if path == 'api' and endpoint & 0x80:
        assert not calls and cleanup == [endpoint]
        assert uc.reg_read(UC_ARM_REG_R0) == 0
        assert uc.reg_read(UC_ARM_REG_PC) == stop
    else:
        assert not cleanup
        selected = endpoint if path == 'api' else 0
        count = min(length, 64) if path == 'api' else 0 if endpoint & 0x80 else length
        selected_buffer = ctx + 0x2a if path == 'vendor' and not endpoint & 0x80 else buffer
        assert calls == [(ctx, selected, selected_buffer, count)]
