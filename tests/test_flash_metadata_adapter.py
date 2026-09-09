"""Execute scalar admission + real snapshot, without any USB dispatch."""
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ, UC_HOOK_CODE,
                     UC_PROT_READ, UC_PROT_EXEC)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                              UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR,
                              UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R5)

ROOT = Path(__file__).resolve().parents[1]
ENTRY, SNAPSHOT, SP = 0x10089ef0, 0x20003f2c, 0x10006000
ALIGNED_ENTRY = 0x10089f78
OUT, ACTUAL = 0x10005a2e, 0x10005ae8
VALID = [0x100059c4, 0x002a69c0, 20 << 16, 1, OUT, ACTUAL, 20, 0]
SOURCES = [(0x10007aa0, 1), (0x10007aa1, 1), (0x10007aa2, 1),
           (0x10007aa4, 4), (0x10007a60, 1), (0x10007a9c, 4)]


@pytest.fixture(scope='module', params=['isolated', 'combined'])
def code(tmp_path_factory, request):
    directory = tmp_path_factory.mktemp('metadata-adapter')
    def build(name):
        output = directory / name
        output.mkdir()
        objects = []
        for source in ['flash_metadata_adapter_probe', 'flash_metadata_arm_probe']:
            obj = output / (source + '.o')
            subprocess.run(['clang', '--target=armv7m-none-eabi',
                '-mcpu=cortex-m3', '-mthumb', '-Oz', '-ffreestanding',
                '-fno-builtin', '-fno-stack-protector', '-mno-unaligned-access',
                '-fstack-usage', '-Wall', '-Wextra', '-Werror', '-c',
                str(ROOT / 'tests' / (source + '.c')), '-o', str(obj)], check=True)
            objects.append(str(obj))
        entry_obj = output / 'metadata_entry.o'
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-c', str(ROOT/'tests/flash_metadata_entry.S'),
            '-o', str(entry_obj)], check=True)
        objects.append(str(entry_obj))
        elf = output / 'probe.elf'
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
            str(ROOT / 'tests/flash-metadata-adapter-probe.ld'),
            *objects, '-o', str(elf)], check=True)
        result = []
        for section in ['adapter', 'snapshot', 'entry']:
            binary = output / (section + '.bin')
            subprocess.run(['llvm-objcopy', '--dump-section',
                            f'.{section}={binary}', str(elf)], check=True)
            result.append(binary.read_bytes())
        frames = {}
        for usage in output.glob('*.su'):
            for line in usage.read_text().splitlines():
                function, size, kind = line.split('\t')
                assert kind == 'static'
                frames[function.rsplit(':', 1)[-1]] = int(size)
        return result, frames
    binaries, frames = build('one')
    assert (binaries, frames) == build('two')
    assert len(binaries[0]) <= 272 and len(binaries[1]) == 108
    stack = sum(frames.values())
    print(f'adapter={len(binaries[0])} snapshot={len(binaries[1])} frames={frames}')
    if request.param == 'combined':
        sys.path.insert(0, str(ROOT / 'tests'))
        from test_reader_cancel_combined import combined
        linked = combined('--with-ram-metadata-entry')
        actual = [(linked / name).read_bytes() for name in
                  ['metadata-adapter.bin', 'flash-metadata.bin', 'metadata-entry.bin']]
        # The isolated script also collects empty .text input sections;
        # their alignment adds two linker-fill bytes after the final thunk.
        # Assert this exact difference, not an arbitrary prefix match.
        assert len(actual[0]) == 134
        assert actual[0] + b'\xd4\xd4' == binaries[0]
        assert actual[1] == binaries[1]
        assert actual[2] == binaries[2]
        binaries = actual
    return binaries, stack


# Exhaustive scalar-policy coverage lives in test_flash_metadata_request.py;
# these exercise actual Thumb control flow and pointer dereference boundaries.
CASES = [(None, None, 1), (6, 64, 1), (6, 0xffffffff, 1)]
CASES += [(i, value, expected) for i, values, expected in [
    (0, [0, 0x100059c5], -1),
    (1, [0x002a6940, 0x002a69c1], -1),
    (1, [0x002969c0, 0x002a68c0, 0], 0),
    (2, [0, 19 << 16, 21 << 16, (20 << 16) | 1], -1),
    (3, [0, 2, 0xffffffff], -1),
    (4, [0, OUT - 1, OUT + 1, 0xdeadbeef], -1),
    (5, [0, ACTUAL - 1, ACTUAL + 1, 0xdeadbeef], -1),
    (6, [0, 19], -1), (7, [1, 0xffffffff], -1),
] for value in values]


@pytest.mark.parametrize('index,value,expected', CASES)
@pytest.mark.parametrize('wrapped,alignment', [(False, 0), (True, 0), (True, 4)])
def test_adapter_access_bounds(code, index, value, expected, wrapped, alignment):
    (adapter, snapshot, entry), stack = code
    sp = SP + alignment
    if wrapped:
        stack += 24 + alignment
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x10000)
    for address, binary in [(ENTRY, adapter), (SNAPSHOT, snapshot)]:
        uc.mem_map(address & ~0xfff, 0x1000)
        uc.mem_write(address, binary)
        if address == ENTRY:
            uc.mem_write(ALIGNED_ENTRY, entry)
        uc.mem_protect(address & ~0xfff, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
    uc.mem_write(OUT - 1, b'\xa5' * 22)
    uc.mem_write(ACTUAL - 1, b'\xa5' * 4)
    uc.mem_write(0x10007aa0, bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60, b'\x01')
    uc.mem_write(0x10007a9c, struct.pack('<I', 0xdeadbeef))
    args = VALID.copy()
    if index is not None:
        args[index] = value
    uc.mem_write(sp, struct.pack('<4I', *args[4:]))
    reads, writes = [], []
    def memory(machine, access, address, size, value, user):
        if access == UC_MEM_READ:
            if (sp - stack <= address and address + size <= sp + 16 or
                ENTRY <= address and address + size <= ENTRY + len(adapter) or
                ALIGNED_ENTRY <= address and address + size <= ALIGNED_ENTRY + len(entry) or
                SNAPSHOT <= address and address + size <= SNAPSHOT + len(snapshot)):
                return
            reads.append((address, size))
        else:
            if sp - stack <= address and address + size <= sp:
                return
            assert expected == 1
            assert (OUT <= address and address + size <= OUT + 20 or
                    ACTUAL <= address and address + size <= ACTUAL + 2)
            writes.append((address, size))
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    entered = []
    def instructions(machine, address, size, user):
        if address == ENTRY:
            assert machine.reg_read(UC_ARM_REG_SP) % 8 == 0
            entered.append(address)
    uc.hook_add(UC_HOOK_CODE, instructions)
    for register, argument in zip([UC_ARM_REG_R0, UC_ARM_REG_R1,
                                  UC_ARM_REG_R2, UC_ARM_REG_R3], args):
        uc.reg_write(register, argument)
    uc.reg_write(UC_ARM_REG_R4, 0x44444444)
    uc.reg_write(UC_ARM_REG_R5, 0x55555555)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, 0x10000001)
    uc.emu_start((ALIGNED_ENTRY if wrapped else ENTRY) | 1, 0x10000000, count=500)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x10000000
    assert uc.reg_read(UC_ARM_REG_SP) == sp
    assert entered == [ENTRY]
    assert uc.reg_read(UC_ARM_REG_R4) == 0x44444444
    assert uc.reg_read(UC_ARM_REG_R5) == 0x55555555
    assert uc.reg_read(UC_ARM_REG_R0) == expected & 0xffffffff
    if expected == 1:
        assert reads == SOURCES
        assert bytes(uc.mem_read(OUT, 20)) == (b'FLS1' + bytes.fromhex('ef401300') +
                                            struct.pack('<III', 0x80000, 1, 0xdeadbeef))
        assert bytes(uc.mem_read(ACTUAL, 2)) == b'\x14\x00'
        assert writes[-1] == (ACTUAL, 2)
    else:
        assert reads == writes == []
        assert bytes(uc.mem_read(OUT, 20)) == b'\xa5' * 20
        assert bytes(uc.mem_read(ACTUAL, 2)) == b'\xa5' * 2
    for address in [OUT - 1, OUT + 20, ACTUAL - 1, ACTUAL + 2]:
        assert bytes(uc.mem_read(address, 1)) == b'\xa5'
    assert bytes(uc.mem_read(sp, 16)) == struct.pack('<4I', *args[4:])
