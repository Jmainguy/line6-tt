"""Real guarded snapshot execution; capture/MMIO are explicit fixtures."""
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ,
                     UC_PROT_READ, UC_PROT_EXEC, UC_HOOK_CODE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
    UC_ARM_REG_R8, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_flash_metadata_adapter import (code, ROOT, ENTRY, SNAPSHOT, ALIGNED_ENTRY,
                                        SP, OUT, ACTUAL, VALID, SOURCES)
from test_reader_cancel_combined import combined
from test_reader_stock_mask import stock_bytes
from test_metadata_claim_branch import claim_branch, BRANCH, LEGACY

GUARD, EPOCH, PENDING = 0x2000d6b8, 0x200023e8, 0x400061ac
RESULT = 0x2000d790


@pytest.fixture(scope='module', params=[False, 'isolated', 'combined'])
def result_wrapper(tmp_path_factory, request):
    if not request.param:
        return None
    directory = tmp_path_factory.mktemp('metadata-result')
    def build(name):
        obj, elf, binary = [directory/(name+suffix) for suffix in ('.o', '.elf', '.bin')]
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mno-unaligned-access', '-fstack-usage', '-Wall', '-Wextra', '-Werror',
            '-c', str(ROOT/'tests/flash_metadata_result_probe.c'), '-o', str(obj)], check=True)
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
            str(ROOT/'tests/flash-metadata-result-probe.ld'), str(obj), '-o', str(elf)], check=True)
        subprocess.run(['llvm-objcopy', '--dump-section', f'.result={binary}', str(elf)], check=True)
        usage = obj.with_suffix('.su').read_text().strip().split('\t')
        assert usage[-1] == 'static'
        return binary.read_bytes(), int(usage[-2])
    first = build('one')
    assert first == build('two')
    print(f'result wrapper={len(first[0])} frame={first[1]}')
    if request.param == 'combined':
        linked = combined('--with-ram-metadata-result')
        actual = (linked/'metadata-result.bin').read_bytes()
        assert actual == first[0]
        return actual, first[1]
    return first


@pytest.fixture(scope='module', params=['isolated', 'combined'])
def guard(tmp_path_factory, request):
    directory = tmp_path_factory.mktemp('metadata-guard')
    def build(name):
        obj, elf, binary = [directory/(name+suffix) for suffix in ('.o', '.elf', '.bin')]
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin', '-fno-stack-protector',
            '-mno-unaligned-access', '-fstack-usage', '-DTT_SETUP_BOOT_EPOCH=1',
            '-Wall', '-Wextra', '-Werror', '-c',
            str(ROOT/'tests/flash_metadata_guard_probe.c'), '-o', str(obj)], check=True)
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
            str(ROOT/'tests/flash-metadata-guard-probe.ld'), str(obj), '-o', str(elf)], check=True)
        subprocess.run(['llvm-objcopy', '--dump-section', f'.guard={binary}', str(elf)], check=True)
        usage = obj.with_suffix('.su').read_text().strip().split('\t')
        assert usage[-1] == 'static'
        return binary.read_bytes(), int(usage[-2])
    first = build('one')
    assert first == build('two')
    print(f'guard={len(first[0])} frame={first[1]}')
    if request.param == 'combined':
        linked = combined('--with-ram-metadata-guard')
        actual = (linked/'metadata-guard.bin').read_bytes()
        # Isolated empty .text collection appends two alignment-fill bytes.
        assert len(actual) == 214
        assert actual + b'\xd4\xd4' == first[0]
        return actual, first[1]
    return first


@pytest.mark.parametrize('mask', [0, 1])
@pytest.mark.parametrize('scenario', ['valid', 'pending', 'boot', 'zero', 'closed',
    'stale', 'word0', 'word1', 'unowned', 'bad-pointer'])
def test_capture_guard(code, guard, result_wrapper, claim_branch, mask, scenario):
    (adapter, snapshot, entry), subtree = code
    binary, frame = guard
    stack = frame + 24 + subtree  # guard calls aligned wrapper from aligned SP
    if result_wrapper:
        stack += result_wrapper[1]
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for address in (0x10000000, 0x10089000, 0x20002000, 0x20003000,
                    0x2000d000, 0x40006000):
        uc.mem_map(address, 0x10000 if address == 0x10000000 else 0x1000)
    for address, data in [(ENTRY, adapter), (SNAPSHOT, snapshot),
                          (ALIGNED_ENTRY, entry), (GUARD, binary)]:
        uc.mem_write(address, data)
    if result_wrapper:
        uc.mem_write(RESULT, result_wrapper[0])
    uc.mem_write(BRANCH, claim_branch)
    for page in (0x10089000, 0x20003000, 0x2000d000):
        uc.mem_protect(page, 0x1000, UC_PROT_READ | UC_PROT_EXEC)
    args = VALID.copy()
    epoch, generation, setup0, setup1 = 2, 2, args[1], args[2]
    pending = int(scenario == 'pending')
    if scenario == 'boot': epoch = generation = 1
    if scenario == 'zero': epoch = generation = 0
    if scenario == 'closed': epoch = generation = 0xffffffff
    if scenario == 'stale': generation = 3
    if scenario == 'word0': setup0 ^= 1
    if scenario == 'word1': setup1 ^= 1
    if scenario == 'unowned': args[1] = 0x002969c0
    if scenario == 'bad-pointer': args[4] = 0xdeadbeef
    uc.mem_write(EPOCH, struct.pack('<4I', epoch, generation, setup0, setup1))
    uc.mem_write(PENDING, struct.pack('<I', pending))
    uc.mem_write(SP, struct.pack('<4I', *args[4:]))
    uc.mem_write(OUT-1, b'\xa5'*22)
    uc.mem_write(ACTUAL-1, b'\xa5'*4)
    uc.mem_write(0x10007aa0, bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60, b'\x01')
    uc.mem_write(0x10007a9c, struct.pack('<I', 0xdeadbeef))
    observed, pending_reads, writes = [], [], []
    def memory(machine, access, address, size, value, user):
        if SP-stack <= address and address+size <= SP+16:
            if access != UC_MEM_READ: assert address+size <= SP
            return
        if access == UC_MEM_READ:
            if result_wrapper and RESULT <= address and address+size <= RESULT+len(result_wrapper[0]):
                return
            if any(start <= address and address+size <= start+len(data) for start, data in
                   [(ENTRY, adapter), (SNAPSHOT, snapshot), (ALIGNED_ENTRY, entry), (GUARD, binary)]):
                return
            assert machine.reg_read(UC_ARM_REG_PRIMASK) == 1
            if address == PENDING:
                assert size == 4
                pending_reads.append(address)
            elif EPOCH <= address and address+size <= EPOCH+16:
                assert size == 4
            else:
                observed.append((address, size))
        else:
            assert scenario == 'valid' and machine.reg_read(UC_ARM_REG_PRIMASK) == 1
            assert OUT <= address and address+size <= OUT+20 or address == ACTUAL and size == 2
            writes.append((address, size))
    memory_hook = uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, memory)
    for register, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
        uc.reg_write(register, value)
    uc.reg_write(UC_ARM_REG_SP, SP)
    uc.reg_write(UC_ARM_REG_LR, 0x10000001)
    uc.reg_write(UC_ARM_REG_PRIMASK, mask)
    uc.emu_start((RESULT if result_wrapper else GUARD) | 1, 0x10000000, count=750)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x10000000
    assert uc.reg_read(UC_ARM_REG_SP) == SP
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    expected = 1 if scenario == 'valid' else 0 if scenario == 'unowned' else 0xffffffff
    assert uc.reg_read(UC_ARM_REG_R0) == (int(expected == 1) if result_wrapper else expected)
    if result_wrapper:
        assert uc.reg_read(UC_ARM_REG_R1) == int(scenario != 'unowned')
    assert pending_reads == ([] if scenario in ('unowned', 'bad-pointer') else [PENDING])
    assert observed == (SOURCES if scenario == 'valid' else [])
    if scenario == 'valid':
        assert bytes(uc.mem_read(OUT, 20)) == b'FLS1'+bytes.fromhex('ef401300')+struct.pack('<III', 0x80000, 1, 0xdeadbeef)
        assert bytes(uc.mem_read(ACTUAL, 2)) == b'\x14\x00'
        assert writes[-1] == (ACTUAL, 2)
    else:
        assert not writes
        assert bytes(uc.mem_read(OUT, 20)) == b'\xa5'*20
        assert bytes(uc.mem_read(ACTUAL, 2)) == b'\xa5'*2
    assert bytes(uc.mem_read(EPOCH, 16)) == struct.pack('<4I', epoch, generation, setup0, setup1)
    assert bytes(uc.mem_read(SP, 16)) == struct.pack('<4I', *args[4:])
    for address in (OUT-1, OUT+20, ACTUAL-1, ACTUAL+2):
        assert bytes(uc.mem_read(address, 1)) == b'\xa5'
    if result_wrapper:
        # Supply a fixture lower-handler frame, then execute the real branch
        # and pinned stock epilogue. The upstream ABI restoration is not yet
        # wired: this fixture makes that remaining prerequisite explicit.
        uc.hook_del(memory_hook)
        raw = stock_bytes()
        uc.mem_map(0x10010000, 0x10000)
        uc.mem_write(0x1000b9a8, raw(0x1000b9a8, 6))
        saved_frame = [0x22222222, 0x33333333, 0x44444444, 0x55555555,
                       0x66666666, 0x77777777, 0x88888888, 0x10000301]
        uc.mem_write(SP, struct.pack('<8I', *saved_frame))
        for register, value in [(UC_ARM_REG_R4, 20), (UC_ARM_REG_R5, 1),
            (UC_ARM_REG_R6, 0x69), (UC_ARM_REG_R7, ACTUAL), (UC_ARM_REG_R8, OUT)]:
            uc.reg_write(register, value)
        fallbacks = []
        def legacy(machine, address, size, user):
            if address == LEGACY:
                fallbacks.append(address)
                machine.emu_stop()
        branch_hook = uc.hook_add(UC_HOOK_CODE, legacy)
        uc.emu_start(BRANCH | 1, 0x10000300, count=50)
        uc.hook_del(branch_hook)
        if scenario == 'unowned':
            assert fallbacks == [LEGACY]
            assert uc.reg_read(UC_ARM_REG_SP) == SP
            assert uc.reg_read(UC_ARM_REG_R5) == 1
            assert uc.reg_read(UC_ARM_REG_R7) == ACTUAL
            assert uc.reg_read(UC_ARM_REG_R8) == OUT
        else:
            assert fallbacks == []
            assert uc.reg_read(UC_ARM_REG_PC) == 0x10000300
            assert uc.reg_read(UC_ARM_REG_SP) == SP+32
            assert uc.reg_read(UC_ARM_REG_R0) == int(scenario == 'valid')
            for register, value in zip((UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
                UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8), saved_frame):
                assert uc.reg_read(register) == value
        assert bytes(uc.mem_read(SP, 32)) == struct.pack('<8I', *saved_frame)
    if result_wrapper and scenario != 'unowned':
        # Resume the stock task model with the real epilogue's result. Its
        # upstream frame/continuation is still fixture-controlled, not installed.
        stock_result = uc.reg_read(UC_ARM_REG_R0)
        raw = stock_bytes()
        uc.mem_write(0x10012dde, raw(0x10012dde, 0x10012f64-0x10012dde))
        uc.mem_write(0x100127c8, raw(0x100127c8, 0x38))
        uc.mem_write(VALID[0]+0x128, struct.pack('<II', args[1], args[2]))
        uc.mem_write(VALID[0]+0x120, struct.pack('<I', OUT))
        uc.mem_write(SP+16, struct.pack('<I', stock_result))
        calls = []
        def instruction(machine, address, size, user):
            if address not in (0x10011fd8, 0x10011e94): return
            assert machine.reg_read(UC_ARM_REG_R0) == VALID[0]
            assert machine.reg_read(UC_ARM_REG_R1) == 0x80
            if address == 0x10011fd8:
                assert scenario == 'valid'
                assert machine.reg_read(UC_ARM_REG_R2) == OUT
                assert machine.reg_read(UC_ARM_REG_R3) == 20
                machine.reg_write(UC_ARM_REG_R0, 20)
            calls.append(address)
            machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))
        uc.hook_add(UC_HOOK_CODE, instruction)
        uc.reg_write(UC_ARM_REG_R4, VALID[0])
        uc.reg_write(UC_ARM_REG_SP, SP)
        uc.emu_start(0x10012ddf, 0x10012f64, count=150)
        assert uc.reg_read(UC_ARM_REG_PC) == 0x10012f64
        assert uc.reg_read(UC_ARM_REG_SP) == SP
        assert calls == ([0x10011fd8] if scenario == 'valid' else [0x10011e94])
        assert bytes(uc.mem_read(ACTUAL, 2)) == b'\x00\x00'
