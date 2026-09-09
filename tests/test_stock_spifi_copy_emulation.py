"""Execute stock staged-copy code; stream and flash methods are modeled, no USB."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


def execute(length, fail=None):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0x10000)
    uc.mem_write(0x100848E8, raw(0x100848E8, 0x114))
    # Use real geometry getters; erase/program are spies, not controller models.
    uc.mem_write(0x10010E08, raw(0x10010E08, 0x1A))
    erase, program, stream, obj = 0x10000100, 0x10000110, 0x10000200, 0x10000300
    for addr in (erase, program, 0x100848DC, 0x100845D0):
        uc.mem_write(addr, bytes.fromhex('7047'))
    def put(addr, value):
        uc.mem_write(addr, struct.pack('<I', value))
    put(obj, erase | 1)
    put(obj + 4, program | 1)
    put(obj + 0x14, 0x10010E09)
    put(obj + 0x18, 0x10010E1D)
    header = bytearray(0x34)
    struct.pack_into('<I', header, 4, 0x100)
    struct.pack_into('<I', header, 0x28, length)
    struct.pack_into('<I', header, 0x30, 0x10000)
    payload = bytes((i * 13 + i // 256) & 255 for i in range(length))
    image = bytes(header) + bytes(0x100 - len(header)) + payload
    sp, stop = 0x10007000, 0x10000000
    uc.mem_write(sp - 0x1000, b'\xa5' * 0x1000)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, stop | 1)
    uc.reg_write(UC_ARM_REG_R0, stream)
    uc.reg_write(UC_ARM_REG_R1, obj)
    position, events = 0, []
    returned = False
    def code(machine, address, size, user):
        nonlocal position, returned
        r0, r1, r2 = (machine.reg_read(r) for r in
                      (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if address == stop:
            returned = True
            machine.emu_stop()
        elif address == 0x100848DC:
            assert r0 == stream
            position = r1
            events.append(('seek', position))
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif address == 0x100845D0:
            assert r0 == stream and position + r2 <= len(image)
            events.append(('read', position, r2))
            error = fail == 'payload_read' and position >= 0x100
            if not error:
                machine.mem_write(r1, image[position:position+r2])
                position += r2
            machine.reg_write(UC_ARM_REG_R0, 0xFFFFFFF9 if error else 0)
        elif address == erase:
            assert r0 == obj
            events.append(('erase', r1))
            machine.reg_write(UC_ARM_REG_R0, 0xFFFFFFF9 if fail == 'erase' else 0)
        elif address == program:
            assert r0 == obj
            # Fixed page extent is separately pinned in test_stock_spifi_backend.
            events.append(('program', r2, bytes(machine.mem_read(r1, 256))))
            machine.reg_write(UC_ARM_REG_R0, 0xFFFFFFF9 if fail == 'program' else 0)
    uc.hook_add(UC_HOOK_CODE, code)
    uc.emu_start(0x100848E9, 0, count=100000)
    assert returned, 'instruction limit reached without return'
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    return events, uc.reg_read(UC_ARM_REG_R0), payload


@pytest.mark.parametrize('length', [1, 4, 255, 256, 257, 65536, 65537, 0x1D004, 0x20000])
def test_partial_pages_preserve_previous_buffer_tail(length):
    events, result, payload = execute(length)
    assert result == 0
    erases = [e[1] for e in events if e[0] == 'erase']
    pages = [e for e in events if e[0] == 'program']
    assert erases == list(range(0x10000, 0x10000 + length, 65536))
    assert [e[1] for e in pages] == list(range(0x10000, 0x10000 + length, 256))
    assert max(i for i,e in enumerate(events) if e[0] == 'erase') < next(
        i for i,e in enumerate(events) if e[0] == 'program')
    written = b''.join(e[2] for e in pages)
    assert written[:length] == payload
    remainder = length % 256
    if remainder:
        expected_tail = (payload[-remainder-256:-remainder][remainder:]
                         if length > 256 else b'\xa5' * (256-remainder))
        assert written[length:] == expected_tail


@pytest.mark.parametrize('fail', ['erase', 'payload_read', 'program'])
def test_failure_returns_without_implicit_rollback(fail):
    events, result, _ = execute(257, fail)
    assert result == 0xFFFFFFF9
    assert [e[1] for e in events if e[0] == 'erase'] == [0x10000]
    pages = [e for e in events if e[0] == 'program']
    assert len(pages) == (1 if fail == 'program' else 0)


@pytest.mark.parametrize('length', [0x20001, 0x20600, 0x30000])
def test_third_sector_is_not_rejected_by_stock_copier(length):
    """Model only: enlarging Main's erase footprint is NOT flash permission.

    0x20600 covers the current approximate integration deficit rounded up to
    a page. 0x30000 reaches, but does not erase, Recovery's start at 0x40000.
    Actual contents/ownership of the third sector and caller admission remain
    unknown; the copier itself has no original-two-sector restriction.
    """
    events, result, payload = execute(length)
    assert result == 0
    assert [e[1] for e in events if e[0] == 'erase'] == [
        0x10000, 0x20000, 0x30000]
    pages = [e for e in events if e[0] == 'program']
    assert [e[1] for e in pages] == list(range(0x10000, 0x10000 + length, 256))
    assert all(e[1] + 256 <= 0x40000 for e in pages)
    assert b''.join(e[2] for e in pages)[:length] == payload
    assert max(i for i, e in enumerate(events) if e[0] == 'erase') < next(
        i for i, e in enumerate(events) if e[0] == 'program')
