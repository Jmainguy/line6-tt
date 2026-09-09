"""Private descriptor image compared with actual pinned stock builder output.

No QH linking, live descriptor writes, hardware ownership or prime is proved.
"""
import ctypes
import random
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes


@pytest.fixture(scope='module')
def prepare(tmp_path_factory):
    directory = tmp_path_factory.mktemp('metadata-descriptor')
    library = directory/'descriptor.so'
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
        '-shared', '-fPIC', '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
        str(ROOT/'tests/metadata_descriptor_probe.c'), '-o', str(library)], check=True)
    function = ctypes.CDLL(str(library)).tt_metadata_descriptor_probe
    function.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    function.restype = ctypes.c_int
    return function


@pytest.mark.parametrize('seed', range(16))
def test_private_image_matches_executed_stock(prepare, seed):
    rng = random.Random(seed)
    poison = bytes(rng.getrandbits(8) for _ in range(64))
    private = (ctypes.c_ubyte*64).from_buffer_copy(poison)
    assert prepare(ctypes.addressof(private)+16, 8) == 20
    assert bytes(private[:16])+bytes(private[48:]) == poison[:16]+poison[48:]

    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0x1000)
    uc.mem_map(0x2000c000, 0x2000)
    uc.mem_map(0x40006000, 0x1000)
    raw = stock_bytes()
    for address, size in [(0x100118e4, 0x12), (0x10011a74, 0xc0)]:
        uc.mem_write(address, raw(address, size))
    uc.mem_write(0x10005b0c, struct.pack('<II', 0x2000d000, 0x2000c800))
    uc.mem_write(0x2000d020, poison[16:48])
    uc.mem_write(0x2000c840, poison)
    def instruction(machine, address, size, user):
        if address != 0x10080c58: return
        assert [machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)] == [0x2000d020, 0, 32]
        machine.mem_write(0x2000d020, bytes(32))
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE, instruction)
    for reg, value in [(UC_ARM_REG_R0, 0x100059c4), (UC_ARM_REG_R1, 0x80),
                       (UC_ARM_REG_R2, 0x10005a2e), (UC_ARM_REG_R3, 20),
                       (UC_ARM_REG_SP, 0x10007000), (UC_ARM_REG_LR, 0x10001001)]:
        uc.reg_write(reg, value)
    uc.emu_start(0x10011a75, 0x10001000, count=300)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x10001000
    assert uc.reg_read(UC_ARM_REG_R0) == 20
    assert bytes(private[16:48]) == bytes(uc.mem_read(0x2000d020, 32))


@pytest.mark.parametrize('words', [0, 1, 7, 8, 9, 0xffffffff])
@pytest.mark.parametrize('offset', [0, 1, 2, 3, 4])
def test_bounds_and_alignment(prepare, words, offset):
    storage = (ctypes.c_ubyte*64)(*([0xa5]*64))
    before = bytes(storage)
    accepted = words >= 8 and offset % 4 == 0
    assert prepare(ctypes.addressof(storage)+offset, words) == (20 if accepted else 0)
    if not accepted: assert bytes(storage) == before
    else:
        assert bytes(storage[:offset]) == before[:offset]
        assert bytes(storage[offset+32:]) == before[offset+32:]
    assert prepare(None, words) == 0


def test_arm_build_and_execution(tmp_path):
    binaries = []
    for name in ['one', 'two']:
        obj, binary = tmp_path/(name+'.o'), tmp_path/(name+'.bin')
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mno-unaligned-access', '-Wall', '-Wextra', '-Werror', '-c',
            str(ROOT/'tests/metadata_descriptor_probe.c'), '-o', str(obj)], check=True)
        symbols = subprocess.check_output(['llvm-nm', '--undefined-only', str(obj)], text=True)
        assert not symbols.strip()
        subprocess.run(['llvm-objcopy', '--dump-section', f'.text={binary}', str(obj)], check=True)
        binaries.append(binary.read_bytes())
    assert binaries[0] == binaries[1]
    assert len(binaries[0]) <= 112  # isolated code only, not a placement proof
    for offset in range(4):
        for words in [0, 7, 8, 9]:
            uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
            uc.mem_map(0x10000000, 0x1000)
            uc.mem_map(0x20000000, 0x1000)
            uc.mem_write(0x10000000, binaries[0])
            uc.mem_write(0x20000000, b'\xa5'*64)
            for reg, value in [(UC_ARM_REG_R0, 0x20000000+offset),
                (UC_ARM_REG_R1, words), (UC_ARM_REG_SP, 0x20000800),
                (UC_ARM_REG_LR, 0x10000801)]: uc.reg_write(reg, value)
            uc.emu_start(0x10000001, 0x10000800, count=100)
            assert uc.reg_read(UC_ARM_REG_PC) == 0x10000800
            assert uc.reg_read(UC_ARM_REG_SP) == 0x20000800
            accepted = offset == 0 and words >= 8
            assert uc.reg_read(UC_ARM_REG_R0) == (20 if accepted else 0)
            expected = struct.pack('<8I', 1, 0x148080, 0x10005a2e,
                0x10006000, 0x10006000, 0x10006000, 0x10006000, 0)
            assert bytes(uc.mem_read(0x20000000, 64)) == (
                expected+b'\xa5'*32 if accepted else b'\xa5'*64)
