"""Stock EP0 IN completion mutates dTD before callback, then acknowledges.

Raw instruction execution; callback is either a spy or actual stock mailbox
code. The semaphore signal is spied; W1C store values are recorded.
No claim about actual descriptor retirement or scheduler execution.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_PRIMASK

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('token', [0, 0x8000, 0x148080, 0x20, 0x40, 0xffffffff])
@pytest.mark.parametrize('callback', [False, True, 'stock-idle', 'stock-busy', 'stock-both'])
@pytest.mark.parametrize('bits', [0x10000, 0x10001])
def test_stock_mutates_before_callback_and_acks_after(token, callback, bits):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x20000), (0x10080000, 0x10000),
                       (0x2000d000, 0x1000), (0x40006000, 0x1000)):
        uc.mem_map(base, size)
    uc.mem_write(0x100120b8, raw(0x100120b8, 0x76))
    uc.mem_write(0x10012300, raw(0x10012300, 8))
    uc.mem_write(0x100126c4, raw(0x100126c4, 0x2c))
    controller, table = struct.unpack('<II', raw(0x10012300, 8))
    assert controller == 0x40006000
    ctx, dtd_token, spy, stack = 0x100059c4, 0x2000d024, 0x10001040, 0x10007000
    def put(address, value): uc.mem_write(address, struct.pack('<I', value))
    def get(address): return struct.unpack('<I', uc.mem_read(address, 4))[0]
    put(table + 0xb0, ctx)
    put(table + 0x40, 0x100126c5 if callback == 'stock-both' else 0)
    put(table + 0x70, 0x12345678)
    stock_callback = isinstance(callback, str)
    put(table + 0x44, 0x100126c5 if stock_callback else spy | 1 if callback else 0)
    put(table + 0x74, 0x12345678)
    put(ctx + 0x148, 0x2000d000)
    put(dtd_token, token)
    put(controller + 0x1bc, bits)
    put(0x10004b68, int(callback == 'stock-busy'))
    put(0x10004b58, 7)  # prior event selector, not a new completion
    uc.reg_write(UC_ARM_REG_SP, stack)
    uc.reg_write(UC_ARM_REG_PRIMASK, 1)  # stock IRQ entry guard prerequisite
    timeline = []
    first_event = 2 if callback == 'stock-both' and bits & 1 else 3
    def instruction(m, address, size, user):
        if address == spy or address == 0x100126c4:
            phase = m.reg_read(UC_ARM_REG_R1)
            assert phase in ((2, 3) if callback == 'stock-both' else (3,))
            assert tuple(m.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R2)) == (ctx, 0x12345678)
            timeline.append(('callback', get(dtd_token)))
            if address == spy:
                m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))
        elif address == 0x1008446e:
            assert m.reg_read(UC_ARM_REG_R0) == 0x10004b60
            assert get(0x10004b58) == first_event and get(0x10004b68) == 1
            timeline.append(('signal', 0x10004b60))
            m.reg_write(UC_ARM_REG_PC, m.reg_read(UC_ARM_REG_LR))
    def write(m, access, address, size, value, user):
        if address == dtd_token:
            timeline.append(('dtd', value))
        elif address == controller + 0x1bc:
            timeline.append(('ack', value))
        elif address in (0x10004b58, 0x10004b68):
            timeline.append(('mailbox', address, value))
        else:
            assert stack - 8 <= address <= stack or address == controller + 0x178
    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    uc.emu_start(0x100120b9, 0x1001212e, count=150)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x1001212e
    expected = [('ack', 1)] if bits & 1 else []
    if callback == 'stock-both' and bits & 1:
        expected = [('callback', token), ('mailbox', 0x10004b58, 2),
                    ('mailbox', 0x10004b68, 1), ('signal', 0x10004b60)] + expected
    expected += [('dtd', token | 0x40), ('dtd', token | 0xc0)]
    if callback: expected += [('callback', token | 0xc0)]
    if callback == 'stock-idle' or callback == 'stock-both' and not bits & 1:
        expected += [('mailbox', 0x10004b58, 3), ('mailbox', 0x10004b68, 1),
                     ('signal', 0x10004b60)]
    expected += [('ack', 0x10000)]
    assert timeline == expected
    assert get(dtd_token) == token | 0xc0
    assert uc.reg_read(UC_ARM_REG_SP) == stack
    if stock_callback:
        assert get(0x10004b68) == 1
        assert get(0x10004b58) == (7 if callback == 'stock-busy' else first_event)
        assert uc.reg_read(UC_ARM_REG_R0) == int(callback != 'stock-busy' and first_event == 3)
