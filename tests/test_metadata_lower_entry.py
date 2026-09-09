"""Real stock adapter/prologue + custom chain; lower-hook redirect is modeled.
No firmware is packaged or installed. USB hardware and capture are fixtures.
"""
import struct
import subprocess
import sys
import re
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_CODE, UC_HOOK_MEM_WRITE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_stock_mask import stock_bytes

ROOT = Path(__file__).resolve().parents[1]
LOWER, RESULT, LEGACY = 0x20003f98, 0x2000d790, 0x10017342
CONTEXT, TABLE, STOP = 0x100059c4, 0x10004000, 0x10000300


@pytest.fixture(scope='module', params=['isolated', 'combined', 'hook'])
def image(tmp_path_factory, request):
    directory = tmp_path_factory.mktemp('metadata-lower')
    def build(name):
        obj, elf, binary = [directory/(name+suffix) for suffix in ('.o', '.elf', '.bin')]
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-c', str(ROOT/'tests/flash_metadata_lower_entry.S'), '-o', str(obj)], check=True)
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
            str(ROOT/'tests/flash-metadata-lower-entry.ld'), str(obj), '-o', str(elf)], check=True)
        subprocess.run(['llvm-objcopy', '--dump-section', f'.lower={binary}', str(elf)], check=True)
        return binary.read_bytes()
    lower = build('one')
    assert lower == build('two')
    assert len(lower) <= 104
    print(f'lower adapter={len(lower)}')
    linked = combined({'isolated':'--with-ram-metadata-branch',
                       'combined':'--with-ram-metadata-lower',
                       'hook':'--with-ram-metadata-hook'}[request.param])
    if request.param != 'isolated':
        actual_lower = (linked/'metadata-lower.bin').read_bytes()
        assert actual_lower == lower
        lower = actual_lower
    sections = [(LOWER, lower)]
    for address, name in [(0x10089ef0, 'metadata-adapter.bin'),
        (0x10089f78, 'metadata-entry.bin'), (0x10089fb0, 'metadata-branch.bin'),
        (0x20003f2c, 'flash-metadata.bin'), (0x2000d6b8, 'metadata-guard.bin'),
        (RESULT, 'metadata-result.bin')]:
        sections.append((address, (linked/name).read_bytes()))
    layout = (linked/'ahb-layout.txt').read_text()
    match = re.search(r'([0-9a-f]{8})\s+\d+\s+\w+\s+GLOBAL.*\btt_metadata_legacy_custom\b', layout)
    assert match
    legacy = int(match[1], 16) & ~1
    hook = request.param == 'hook'
    if hook:
        sections += [(0x1001731c, (linked/'ahb-code.bin').read_bytes()),
                     (0x20002400, (linked/'ahb-experimental-code.bin').read_bytes())]
    return sections, legacy, hook, (linked/'ahb-hook.bin').read_bytes()


@pytest.mark.parametrize('alignment', [0, 4])
@pytest.mark.parametrize('mask', [0, 1])
@pytest.mark.parametrize('scenario', ['valid', 'stale', 'pending', 'wrong-length',
                                     'out', 'phase2', 'unowned'])
def test_stock_to_metadata_arguments(image, alignment, mask, scenario):
    sections, legacy, hooked, hook_bytes = image
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    for page in (0x10089000, 0x20002000, 0x20003000, 0x2000d000, 0x40006000):
        uc.mem_map(page, 0x1000)
    for address, binary in sections:
        uc.mem_write(address, binary)
    uc.mem_write(0x10012f70, raw(0x10012f70, 0x90))
    uc.mem_write(0x1000b8fc, raw(0x1000b8fc, 0xcc))
    if hooked:
        uc.mem_write(0x1000b97c, hook_bytes)
    setup0 = 0x002969c0 if scenario == 'unowned' else 0x002a6940 if scenario == 'out' else 0x002a69c0
    setup1 = (21 if scenario == 'wrong-length' else 20) << 16
    phase = 2 if scenario == 'phase2' else 1
    out = CONTEXT + (0x2a if phase == 2 else 0x6a)
    actual = CONTEXT + (0x11c if phase == 2 else 0x124)
    uc.mem_write(out-1, b'\xa5'*22)
    uc.mem_write(actual, b'\xa5\xa5')
    uc.mem_write(CONTEXT+0x128, struct.pack('<II', setup0, setup1))
    uc.mem_write(CONTEXT+0x150, struct.pack('<I', TABLE))
    uc.mem_write(TABLE+0x38, struct.pack('<I', 0x1000b8fd))
    uc.mem_write(0x200023e8, struct.pack('<4I', 2, 3 if scenario == 'stale' else 2, setup0, setup1))
    uc.mem_write(0x400061ac, struct.pack('<I', int(scenario == 'pending')))
    uc.mem_write(0x10007aa0, bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60, b'\x01')
    uc.mem_write(0x10007a9c, struct.pack('<I', 0xdeadbeef))
    sp = 0x10007000 + alignment
    seen = []
    def instruction(machine, address, size, user):
        if address == 0x1000b97c:
            assert machine.reg_read(UC_ARM_REG_SP) == sp-56
            assert bytes(machine.mem_read(sp-56, 8)) == struct.pack('<II', setup0, setup1)
            assert machine.reg_read(UC_ARM_REG_R5) == phase
            assert machine.reg_read(UC_ARM_REG_R7) == actual
            assert machine.reg_read(UC_ARM_REG_R8) == out
            seen.append('lower-hook')
            if not hooked:
                # The hook variant instead executes its real linked branch.
                machine.reg_write(UC_ARM_REG_PC, LOWER | 1)
        elif address == RESULT:
            call_sp = machine.reg_read(UC_ARM_REG_SP)
            assert call_sp == (sp-80)&~7
            assert [machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                UC_ARM_REG_R2, UC_ARM_REG_R3)] == [CONTEXT, setup0, setup1, phase]
            assert bytes(machine.mem_read(call_sp, 16)) == struct.pack('<4I', out, actual, 20, 0)
            seen.append('result')
        elif address == legacy:
            assert scenario == 'unowned'
            assert machine.reg_read(UC_ARM_REG_SP) == sp-56
            assert bytes(machine.mem_read(sp-56, 8)) == struct.pack('<II', setup0, setup1)
            assert machine.reg_read(UC_ARM_REG_R5) == phase
            assert machine.reg_read(UC_ARM_REG_R7) == actual
            assert machine.reg_read(UC_ARM_REG_R8) == out
            seen.append('legacy')
            machine.emu_stop()
    def write(machine, access, address, size, value, user):
        assert (sp-192-alignment <= address and address+size <= sp or
                CONTEXT+0x118 <= address and address+size <= CONTEXT+0x126 or
                scenario == 'valid' and out <= address and address+size <= out+20)
    uc.hook_add(UC_HOOK_CODE, instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    saved = [(UC_ARM_REG_R4, 0x44444444), (UC_ARM_REG_R5, 0x55555555),
             (UC_ARM_REG_R6, 0x66666666), (UC_ARM_REG_R7, 0x77777777), (UC_ARM_REG_R8, 0x88888888)]
    for register, value in saved + [(UC_ARM_REG_R0, CONTEXT), (UC_ARM_REG_R1, phase),
        (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, STOP | 1), (UC_ARM_REG_PRIMASK, mask)]:
        uc.reg_write(register, value)
    uc.emu_start(0x10012f71, STOP, count=1000)
    assert seen == ['lower-hook', 'result'] + (['legacy'] if scenario == 'unowned' else [])
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    if scenario != 'unowned':
        assert uc.reg_read(UC_ARM_REG_PC) == STOP
        assert uc.reg_read(UC_ARM_REG_SP) == sp
        assert uc.reg_read(UC_ARM_REG_R0) == int(scenario == 'valid')
        for register, value in saved:
            assert uc.reg_read(register) == value
    if scenario == 'valid':
        assert bytes(uc.mem_read(out, 20)) == b'FLS1'+bytes.fromhex('ef401300')+struct.pack('<III', 0x80000, 1, 0xdeadbeef)
    else:
        assert bytes(uc.mem_read(out, 20)) == b'\xa5'*20
    # Stock initializes this before custom code; rejection leaves it untouched.
    assert bytes(uc.mem_read(actual, 2)) == struct.pack('<H', setup1 >> 16)
    assert bytes(uc.mem_read(out-1, 1)) == bytes(uc.mem_read(out+20, 1)) == b'\xa5'
