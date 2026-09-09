"""Full candidate layout preservation and private caller-stack staging.

The scratch frame here is an ABI fixture, not an installed consumer or a
proof of total stock task stack headroom under IRQ nesting.
"""
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP,
                              UC_ARM_REG_LR, UC_ARM_REG_PC)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


def test_descriptor_full_layout_and_private_stack():
    baseline = combined('--with-ram-metadata-publication')
    one = combined('--with-ram-metadata-descriptor')
    two = combined('--with-ram-metadata-descriptor')
    assert {p.name for p in one.glob('*.bin')} == {
        p.name for p in baseline.glob('*.bin')} | {'metadata-descriptor.bin'}
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    code = (one/'metadata-descriptor.bin').read_bytes()
    assert len(code) == 64
    assert (one/'metadata_descriptor.su').read_text().rstrip().endswith('\t16\tstatic')
    layout = (one/'ahb-layout.txt').read_text()
    assert 'There are no relocations' in layout
    assert 'tt_metadata_descriptor_probe' in layout
    assert '10017f90' in layout
    # Caller owns/reserves an aligned 32-byte frame; builder saves 16 more bytes.
    # It must copy this image to separately owned DMA memory before returning
    # from that caller. Never publish a pointer into this fixture frame.
    for alignment in [0, 4]:
        uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(0x10017000, 0x1000)
        uc.mem_map(0x10006000, 0x1000)
        uc.mem_write(0x10017f90, code)
        original_sp = 0x10006800+alignment
        sp = (original_sp-32) & ~7
        uc.mem_write(sp-24, b'\xa5'*64)
        writes = []
        def write(machine, access, address, size, value, user):
            assert sp-16 <= address and address+size <= sp+32
            writes.append((address, size))
        uc.hook_add(UC_HOOK_MEM_WRITE, write)
        for reg, value in [(UC_ARM_REG_R0, sp), (UC_ARM_REG_R1, 8),
            (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, 0x10017001)]: uc.reg_write(reg, value)
        uc.emu_start(0x10017f91, 0x10017000, count=100)
        assert uc.reg_read(UC_ARM_REG_PC) == 0x10017000
        assert uc.reg_read(UC_ARM_REG_SP) == sp
        assert uc.reg_read(UC_ARM_REG_R0) == 20
        assert sum(size for address, size in writes if sp <= address < sp+32) == 32
        assert sum(size for address, size in writes if address < sp) == 16
        assert bytes(uc.mem_read(sp, 32)) == struct.pack('<8I', 1, 0x148080,
            0x10005a2e, 0x10006000, 0x10006000, 0x10006000, 0x10006000, 0)
        assert bytes(uc.mem_read(sp-24, 8)) == b'\xa5'*8
        assert bytes(uc.mem_read(sp+32, 8)) == b'\xa5'*8
        assert original_sp-sp == (32 if alignment == 0 else 36)
