"""Whole stock initializer with modeled service leaves; no live DSP traffic."""
import struct
import sys
import subprocess
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import scan

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def guard_image(tmp_path_factory):
    build = tmp_path_factory.mktemp('root-guard')
    obj, elf = build / 'guard.o', build / 'guard.elf'
    subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                    '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                    '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'firmware'),
                    '-c', str(ROOT / 'tests/root_lifetime_guard_probe.c'),
                    '-o', str(obj)], check=True)
    subprocess.run(['ld.lld', '--fatal-warnings', '-T',
                    str(ROOT / 'tests/root_lifetime_guard_probe.ld'),
                    str(obj), '-o', str(elf)], check=True)
    assert 'There are no relocations' in subprocess.check_output(
        ['llvm-readelf', '-r', str(elf)], text=True)
    assert not subprocess.check_output(['llvm-nm', '-u', str(elf)], text=True).strip()
    symbols = {parts[2]: int(parts[0], 16) for line in subprocess.check_output(
        ['llvm-nm', str(elf)], text=True).splitlines() if len(parts := line.split()) == 3}
    out = build / 'code.bin'
    subprocess.run(['llvm-objcopy', '--dump-section', f'.probe={out}', str(elf)], check=True)
    code = out.read_bytes()
    assert len(code) <= 0x6d0
    assert symbols['tt_root_probe_state'] == 0x20002300
    return code, symbols['tt_probe_guarded_root_init'] | 1


def test_direct_initializer_caller_chain():
    image = (Path(__file__).resolve().parents[1] /
             'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    expected = {0x1008339e: 0x100832da, 0x100884c0: 0x1008339a,
                0x10086a82: 0x100884bc, 0x1008038c: 0x10086a7c}
    result = scan(image, set(expected.values()), include_tail=True, include_secondary=True)
    assert {item['address']: item['target'] for item in result['candidates']} == expected
    # Classify candidate sites against pinned Thumb BL encodings. This does
    # not exclude computed calls, alternate entry points or runtime mutation.
    raw = stock_bytes()
    for site, encoding in ((0x1008339e, 'fff79cff'), (0x100884c0, 'faf76bff'),
                           (0x10086a82, '01f01bfd'), (0x1008038c, '06f076fb')):
        assert raw(site, 4).hex() == encoding


@pytest.mark.parametrize('failure', ['argument', 'context', 'register', 'source',
                                    'send', 'collect', 'allocate', None])
@pytest.mark.parametrize('guard_phase', [None, *range(7)])
@pytest.mark.parametrize('entry_mask', [0, 1])
def test_initializer_error_paths_and_mutation_order(failure, guard_phase, entry_mask, guard_image):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0xa000)
    uc.mem_map(0x20002000, 0x2000)
    uc.mem_write(0x100832da, stock_bytes()(0x100832da, 0xc0))
    state = 0x20002300
    state_words = [guard_phase or 0, 0x80000042, 0x80000042, 100, 20, 0xffffffff, 42,
                   16] + [0x314000, 3, 1] * 16
    uc.mem_write(state, struct.pack('<56I', *state_words))
    entry = 0x100832db
    if guard_phase is not None:
        code_bytes, entry = guard_image
        uc.mem_write(0x10089930, code_bytes)
    context, proxy, vtable = 0x10003f60, 0x10003f70, 0x10001000
    sender, stop, sp = 0x10001100, 0x10001200, 0x10006000
    old, new, token, peer, source = 0x10004368, 0x10004388, 0x1234, 0x314000, 0x10005000
    field = context + 0x250
    uc.mem_write(field, struct.pack('<I', old))
    uc.mem_write(proxy, struct.pack('<I', vtable))
    uc.mem_write(vtable + 4, struct.pack('<I', sender | 1))
    leaves = {0x10082ae8: 'context', 0x10082ae2: 'proxy', 0x10082278: 'token',
              0x10082376: 'register', 0x100821c6: 'flag', 0x10081d38: 'source',
              sender: 'send', 0x10082424: 'cancel', 0x100823cc: 'collect',
              0x10081f1a: 'destroy', 0x10081db4: 'allocate'}
    events, writes, saved = [], [], {}

    def check_revoked():
        words = struct.unpack('<56I', uc.mem_read(state, 224))
        assert words[0] == (5 if guard_phase == 5 else 6)
        assert words[1:5] == tuple(state_words[1:5])
        assert words[5:] == (0,) * 51

    def code(machine, address, size, user):
        if address not in leaves:
            return
        name = leaves[address]
        assert machine.reg_read(UC_ARM_REG_PRIMASK) == entry_mask
        if guard_phase is not None:
            check_revoked()
        a, b, c = (machine.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        events.append((name, b) if name == 'flag' else name)
        assert struct.unpack('<I', machine.mem_read(field, 4))[0] == old
        result = 0
        if name == 'context':
            result = 0 if failure == name else context
        elif name == 'proxy':
            result = proxy
        elif name == 'token':
            assert a == context
            result = token
        elif name == 'register':
            assert (a, b) == (context, token)
            assert machine.mem_read(c, 1) == b'\x02'
            saved['reply'] = c + 4
        elif name == 'flag':
            assert a == context and b in (0, 1)
        elif name == 'source':
            assert a == 0
            machine.mem_write(b, struct.pack('<I', source))
            machine.mem_write(c, struct.pack('<I', 3))
        elif name == 'send':
            assert (a, b, c) == (proxy, source, 12)
            assert machine.reg_read(UC_ARM_REG_R3) == 0
            assert struct.unpack('<I', machine.mem_read(machine.reg_read(UC_ARM_REG_SP), 4))[0] == token
        elif name in ('cancel', 'collect'):
            assert (a, b) == (context, token)
            if name == 'collect' and failure != name:
                machine.mem_write(saved['reply'], struct.pack('<I', peer))
        elif name == 'destroy':
            assert a == old
        elif name == 'allocate':
            assert (a, b, c) == (context, 0, peer)
            result = 0 if failure == name else new
        if failure == name and name in ('register', 'source', 'send', 'collect'):
            result = -7
        machine.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    def write(machine, access, address, size, value, user):
        if address == field:
            assert size == 4
            writes.append(value)
        else:
            if state <= address and address + size <= state + 224:
                assert guard_phase is not None
                assert machine.reg_read(UC_ARM_REG_PRIMASK) == 1
            else:
                stack_bound = 48 if guard_phase is None else 80
                assert sp - stack_bound <= address and address + size <= sp

    uc.hook_add(UC_HOOK_CODE, code)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    registers = [UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8]
    for i, register in enumerate(registers):
        uc.reg_write(register, 0xabc000 + i)
    uc.reg_write(UC_ARM_REG_R0, int(failure == 'argument'))
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, stop | 1)
    uc.reg_write(UC_ARM_REG_PRIMASK, entry_mask)
    uc.emu_start(entry, stop, count=3000)
    assert uc.reg_read(UC_ARM_REG_PC) == stop and uc.reg_read(UC_ARM_REG_SP) == sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == entry_mask
    if guard_phase is not None:
        check_revoked()
    else:
        assert bytes(uc.mem_read(state, 224)) == struct.pack('<56I', *state_words)
    assert [uc.reg_read(r) for r in registers] == [0xabc000 + i for i in range(5)]
    prefix = ['context', 'proxy', 'token', 'register', ('flag', 1), 'source',
              'send', ('flag', 0), 'collect', 'destroy', 'allocate']
    expected_events = {
        'argument': [], 'context': prefix[:1], 'register': prefix[:4],
        'source': prefix[:6], 'send': prefix[:8] + ['cancel'],
        'collect': prefix[:9], 'allocate': prefix, None: prefix,
    }
    assert events == expected_events[failure]
    expected_result = -3 if failure == 'argument' else -21 if failure == 'context' else -9 if failure == 'allocate' else -7 if failure else 0
    assert uc.reg_read(UC_ARM_REG_R0) == expected_result & 0xffffffff
    expected_root = 0 if failure == 'allocate' else new if failure is None else old
    assert struct.unpack('<I', uc.mem_read(field, 4))[0] == expected_root
    assert writes == ([expected_root] if failure in ('allocate', None) else [])
