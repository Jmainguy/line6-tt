"""Pinned stock execution: UART selection, not physical peer or live IO proof."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_LR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


@pytest.mark.parametrize('selector,base', [
    (0, 0x40081000), (1, 0x40082000),
    (2, 0x400c1000), (3, 0x400c2000),
])
def test_actual_stock_byte_writer_selects_register_pair(selector, base):
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x1000d000, 0x2000)
    uc.mem_write(0x1000dfe4, raw(0x1000dfe4, 0x60))
    for bank in (0x40081000, 0x40082000, 0x400c1000, 0x400c2000):
        uc.mem_map(bank, 0x1000)
        # Model an always-ready transmitter, not peripheral timing.
        uc.mem_write(bank + 0x14, struct.pack('<I', 0x20))
    writes = []
    uc.hook_add(UC_HOOK_MEM_WRITE,
                lambda u, access, address, size, value, data:
                writes.append((address, size, value)))
    uc.reg_write(UC_ARM_REG_R0, selector)
    uc.reg_write(UC_ARM_REG_R1, 0xbf)
    uc.reg_write(UC_ARM_REG_LR, 0x1000d001)
    uc.emu_start(0x1000dfe5, 0x1000d000, count=100)
    assert uc.reg_read(UC_ARM_REG_R0) == 0
    assert writes == [(base, 4, 0xbf)]


def test_distinct_call_paths_and_receiver_registration():
    raw = stock_bytes()
    def call(address, target):
        assert branch_target(address, *struct.unpack('<HH', raw(address, 4))) == target
    # Framed adapter sends with selector 0, not the generic initializer's 2.
    assert raw(0x100108e2, 4) == bytes.fromhex('00202246')
    call(0x100108da, 0x1000f8b4)
    call(0x100108e6, 0x1000f8d0)
    assert raw(0x1001356e, 4) == bytes.fromhex('02206946')
    call(0x1001357a, 0x1000de24)
    call(0x1001359c, 0x10014330)
    assert struct.unpack('<I', raw(0x10014340, 4))[0] == 0x100141c5
    # Separate receiver starts on 0xf0, not the iWRAP 0xbf marker.
    assert raw(0x100141c4, 8) == bytes.fromhex('0078034bf0280cbf')
    assert raw(0x100135d0, 2) == bytes.fromhex('0220')
    call(0x100135d2, 0x1000e09c)
    call(0x100135da, 0x10014348)
