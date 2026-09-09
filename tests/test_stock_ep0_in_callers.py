"""Direct-call evidence and stock completion continuation; no physical USB.

The branch inventory excludes indirect/conditional calls. Callback and
low-level transmit effects are spies, not a DMA or quiescence model.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
from scan_thumb_calls import scan
from test_reader_stock_mask import stock_bytes


def test_direct_inventory_including_secondary_and_tail():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    result = scan(image, {0x100127c8, 0x100127d2, 0x10011fd8},
                  include_tail=True, include_secondary=True)
    assert [(c['address'], c['target']) for c in result['candidates']] == [
        (0x1000c330, 0x100127d2), (0x100127ce, 0x10011fd8),
        (0x100127e6, 0x10011fd8), (0x10012936, 0x100127c8),
        (0x10012df8, 0x100127d2), (0x10012e00, 0x100127c8),
        (0x10012ed2, 0x100127c8), (0x10012f2e, 0x100127d2)]
    assert not result['scope']['indirect']
    assert not result['scope']['conditional_branches']
    raw = stock_bytes()
    # Additional caller is an actual instruction boundary, not a literal hit:
    # byte-result conditional; context r5 -> r0; BL; branch to epilogue.
    assert raw(0x1000c328, 14) == bytes.fromhex('9df80f305bb1284606f04ffa07e0')
    for line in (ROOT / 'evidence/derived/firmware/phase6/ep0-in-candidate-c330-raw.txt').read_text().splitlines():
        address, rest = line.split(':', 1)
        data = []
        for token in rest.split():
            if len(token) != 2 or any(c not in '0123456789abcdef' for c in token):
                break
            data.append(int(token, 16))
        assert data and raw(int(address, 16), len(data)) == bytes(data)


@pytest.mark.parametrize('remaining', [0, 20, 64, 65])
@pytest.mark.parametrize('class_result', [0, 1, 2])
@pytest.mark.parametrize('vendor_result', [None, 0, 1, 2, 0xffffffff])
def test_completion_only_exact_vendor_claim_suppresses_fallback(
        remaining, class_result, vendor_result):
    raw = stock_bytes()
    context, buffer, table, callback, sp = (
        0x100059c4, 0x10005a2e, 0x10006000, 0x10001000, 0x10007000)
    start, end, prime, dispatcher = 0x10012ef2, 0x10012f64, 0x10011fd8, 0x10012656
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_write(start, raw(start, end-start))
    uc.mem_write(0x100127c8, raw(0x100127c8, 0x38))
    uc.mem_write(context+0x120, struct.pack('<IH', buffer, remaining))
    uc.mem_write(context+0x128, struct.pack('<II', 0x002a69c0, 20 << 16))
    uc.mem_write(context+0x150, struct.pack('<I', table))
    uc.mem_write(table+0x34, struct.pack('<I', 0 if vendor_result is None else callback | 1))
    calls = []

    def hook(machine, address, size, user):
        if address not in (dispatcher, callback, prime):
            return
        args = [machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                              UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if address == prime:
            assert args == [context, 0x80, buffer, min(remaining, 64)]
            value = args[3]  # only model wrapper's returned queued-byte count
        else:
            assert args[:2] == [context, 3]
            value = class_result if address == dispatcher else vendor_result
        calls.append(address)
        machine.reg_write(UC_ARM_REG_R0, value)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_R4, context)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.emu_start(start | 1, end, count=150)
    assert uc.reg_read(UC_ARM_REG_PC) == end
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    sends = class_result == 0 and vendor_result != 1
    assert calls == [dispatcher] + ([] if vendor_result is None else [callback]) + ([prime] if sends else [])
    count = min(remaining, 64) if sends else 0
    assert struct.unpack('<IH', uc.mem_read(context+0x120, 6)) == (buffer+count, remaining-count)
