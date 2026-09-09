"""Execute existing model entry interception and stock body with modeled leaves."""
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_reader_stock_mask import stock_bytes


@pytest.fixture(scope='module')
def model_guard(tmp_path_factory):
    build = tmp_path_factory.mktemp('model-guard')
    objects = []
    for name in ('root_lifetime_guard_probe.c', 'reader_model_hook_probe.S'):
        obj = build / (name + '.o')
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                        '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                        '-I', str(ROOT / 'firmware'), '-c', str(ROOT / 'tests' / name),
                        '-o', str(obj)], check=True)
        objects.append(str(obj))
    elf = build / 'model.elf'
    subprocess.run(['ld.lld', '--fatal-warnings', '-T',
                    str(ROOT / 'tests/model_lifetime_guard_probe.ld'),
                    *objects, '-o', str(elf)], check=True)
    assert not subprocess.check_output(['llvm-nm', '-u', str(elf)], text=True).strip()
    sections = {}
    for section in ('probe', 'model_patch'):
        output = build / (section + '.bin')
        subprocess.run(['llvm-objcopy', '--dump-section', f'.{section}={output}', str(elf)], check=True)
        sections[section] = output.read_bytes()
    assert len(sections['model_patch']) == 4 and len(sections['probe']) <= 0x6d0
    return sections


@pytest.mark.parametrize('failure', ['context', 'descriptor', 'source', 'register',
                                    'send', 'collect', 'rebuild', None])
@pytest.mark.parametrize('guarded', [False, True])
@pytest.mark.parametrize('mask', [0, 1])
def test_model_interception_preserves_stock_outcomes(model_guard, failure, guarded, mask):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, length in ((0x10000000, 0x20000), (0x10080000, 0xa000), (0x20002000, 0x2000)):
        uc.mem_map(base, length)
    uc.mem_write(0x10082bd4, stock_bytes()(0x10082bd4, 0x9c))
    if guarded:
        uc.mem_write(0x10082bd4, model_guard['model_patch'])
        uc.mem_write(0x10089930, model_guard['probe'])
    context, obj, desc, source = 0x10003f60, 0x100044a8, 0x10005000, 0x10005200
    state, sp, stop, token = 0x20002300, 0x10006000, 0x10001000, 0x1234
    uc.mem_write(obj, struct.pack('<5I', 0 if failure == 'context' else context, 0x315030, 0, 7, 77))
    uc.mem_write(desc + 12, struct.pack('<II', 99, int(failure == 'descriptor')))
    uc.mem_write(desc + 0x34, struct.pack('<I', 5))
    initial = [2, 0x80000042, 0x80000042, 100, 20, 0, 42, 1] + [0x315030, 1, 1] + [0] * 45
    uc.mem_write(state, struct.pack('<56I', *initial))
    events = []
    leaves = {0x10081d38: 'source', 0x10082278: 'token', 0x10082376: 'register',
              0x10082020: 'send', 0x100823cc: 'collect', 0x10082424: 'cancel', 0x10082b38: 'rebuild'}
    should_revoke = guarded and failure != 'context'

    def check_policy():
        words = list(struct.unpack('<56I', uc.mem_read(state, 224)))
        expected = initial.copy()
        if should_revoke:
            expected[0] = 6
            expected[6:] = [0] * 50
        assert words == expected

    def code(machine, address, size, user):
        if address not in leaves:
            return
        check_policy()
        assert machine.reg_read(UC_ARM_REG_PRIMASK) == mask
        name = leaves[address]
        events.append(name)
        a, b, c, d = (machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        result = -7 if failure == name else 0
        if name == 'source':
            assert a == 5
            machine.mem_write(b, struct.pack('<I', source))
            machine.mem_write(c, struct.pack('<I', 3))
        elif name == 'token':
            assert a == context
            result = token
        elif name == 'register':
            assert (a, b) == (context, token) and machine.mem_read(c, 1) == b'\x02'
        elif name == 'send':
            assert (a, b, c, d) == (obj, source, 12, token)
        elif name in ('collect', 'cancel'):
            assert (a, b) == (context, token)
        elif name == 'rebuild':
            assert (a, b) == (obj, desc)
            assert struct.unpack('<I', machine.mem_read(obj + 16, 4))[0] == 99
        machine.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    def write(machine, access, address, size, value, user):
        if state <= address and address + size <= state + 224:
            assert should_revoke and machine.reg_read(UC_ARM_REG_PRIMASK) == 1
        elif address == obj + 16:
            assert size == 4 and value == 99 and failure in ('rebuild', None)
        else:
            assert sp - 80 <= address and address + size <= sp

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    saved = [UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8]
    for i, r in enumerate(saved):
        uc.reg_write(r, 0xabc000 + i)
    for r, v in ((UC_ARM_REG_R0, obj), (UC_ARM_REG_R1, desc), (UC_ARM_REG_SP, sp),
                 (UC_ARM_REG_LR, stop | 1), (UC_ARM_REG_PRIMASK, mask)):
        uc.reg_write(r, v)
    uc.emu_start(0x10082bd5, stop, count=3000)
    check_policy()
    assert uc.reg_read(UC_ARM_REG_PC) == stop and uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    assert [uc.reg_read(r) for r in saved] == [0xabc000 + i for i in range(5)]
    full = ['source', 'token', 'register', 'send', 'collect', 'rebuild']
    expected_events = {'context': [], 'descriptor': [], 'source': full[:1],
                       'register': full[:3], 'send': full[:4] + ['cancel'],
                       'collect': full[:5], 'rebuild': full, None: full}
    assert events == expected_events[failure]
    result = -4 if failure == 'context' else -2 if failure == 'descriptor' else -7 if failure else 0
    assert uc.reg_read(UC_ARM_REG_R0) == result & 0xffffffff
    assert struct.unpack('<I', uc.mem_read(obj + 16, 4))[0] == (99 if failure in ('rebuild', None) else 77)
