"""Combined session-reader root patch linkage; no packaging/install authority."""
import struct
import subprocess
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_combined_root_lifetime_deterministic_link():
    builds = []
    for _ in range(2):
        result = subprocess.check_output(['bash', str(ROOT / 'tools/build_ahb_state_probe.sh'),
                                          '--with-root-lifetime'], text=True)
        builds.append(Path(result.split('Offline state probe: ')[1].strip()))
    first, second = builds
    for name in ('ahb-code.bin', 'reader-code.bin', 'ahb-state.bin',
                 'ahb-experimental-code.bin', 'root_init_patch.bin',
                 'service_policy_patch.bin'):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    elf = first / 'ahb-state.elf'
    symbols = {parts[2]: int(parts[0], 16) & ~1 for line in subprocess.check_output(
        ['llvm-nm', str(elf)], text=True).splitlines() if len(parts := line.split()) == 3}
    assert not subprocess.check_output(['llvm-nm', '-u', str(elf)], text=True).strip()
    assert 'There are no relocations' in (first / 'ahb-layout.txt').read_text()
    patch = (first / 'root_init_patch.bin').read_bytes()
    hook = symbols['tt_probe_root_intercept']
    assert len(patch) == 4
    assert branch_target(0x100832da, *struct.unpack('<HH', patch), include_tail=True) == hook
    service_patch = (first / 'service_policy_patch.bin').read_bytes()
    assert len(service_patch) == 4
    assert branch_target(0x10086a82, *struct.unpack('<HH', service_patch)) == \
        symbols['tt_probe_service_policy_trampoline']
    assert stock_bytes()(0x10086a82, 4).hex() == '01f01bfd'
    reader = (first / 'reader-code.bin').read_bytes()
    body = reader[hook - 0x10089930:hook - 0x10089930 + 20]
    assert body[:4] == bytes.fromhex('2de90f50')
    assert body[8:12] == bytes.fromhex('bde80f50')
    assert body[12:16] == stock_bytes()(0x100832da, 4)
    assert branch_target(hook + 16, *struct.unpack('<HH', body[16:]), include_tail=True) == 0x100832de
    target = branch_target(hook + 4, *struct.unpack('<HH', body[4:8]))
    dis = (first / 'ahb-disassembly.txt').read_text()
    if target != symbols['tt_probe_policy_revoke']:
        thunk_name = next(name for name, address in symbols.items()
                          if address == target and 'Thunk_tt_probe_policy_revoke' in name)
        thunk = dis.split(f'<{thunk_name}>:')[1].split('\n\n')[0]
        assert 'movt\tr12, #0x2000' in thunk and 'bx\tr12' in thunk
    assert (first / 'ahb-state.bin').read_bytes() == b'TTB3' + bytes(832)
    print('combined sizes:', {name: (first / name).stat().st_size for name in
          ('ahb-code.bin', 'reader-code.bin', 'ahb-state.bin', 'ahb-experimental-code.bin')})
    for mask in (0, 1):
        execute_integrated_guard(first, symbols, mask, None, 0)
        for phase in range(7):
            for count in (0, 1, 16, 17, 0xffffffff):
                execute_integrated_guard(first, symbols, mask, phase, count)


def execute_integrated_guard(build, symbols, mask, phase, count, ahb_code_start=0x20002400):
    """Actual linked session helper; stop before first stock body instruction."""
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x20000), (0x10080000, 0xa000), (0x20002000, 0x2000)):
        uc.mem_map(base, size)
    for address, name in ((0x1001731c, 'ahb-code.bin'), (0x10089930, 'reader-code.bin'),
                          (0x200020a4, 'ahb-state.bin'), (ahb_code_start, 'ahb-experimental-code.bin'),
                          (0x100832da, 'root_init_patch.bin')):
        uc.mem_write(address, (build / name).read_bytes())
    lifecycle = symbols['tt_probe_state']
    session = symbols['tt_probe_session']
    policy = symbols['tt_probe_policy']
    count_address = symbols['tt_probe_policy_count']
    pristine = phase is None
    words = [0] * 7 if pristine else [phase, 0x80000042, 0x80000042, 100, 20, 0xffffffff, 42]
    uc.mem_write(lifecycle, struct.pack('<7I', *words))
    cookie = bytes(16) if pristine else bytes(range(1, 17))
    uc.mem_write(session, struct.pack('<I', 0 if pristine else 1) + cookie)
    uc.mem_write(count_address, struct.pack('<I', count))
    uc.mem_write(policy, struct.pack('<48I', *([0x315030, 3, 1] * 16)))
    journal = bytes(range(16))
    # Clang splits this private aggregate into four consecutive field symbols.
    journal_address = symbols['tt_probe_transaction.0']
    assert [symbols[f'tt_probe_transaction.{i}'] for i in range(4)] == [journal_address + 4*i for i in range(4)]
    uc.mem_write(journal_address, journal)
    expected = bytearray(uc.mem_read(0x20002000, 0x2000))

    def expect(address, data):
        offset = address - 0x20002000
        expected[offset:offset + len(data)] = data

    if not pristine:
        words[0] = 5 if phase == 5 else 6
        words[5:] = [0, 0]
        expect(lifecycle, struct.pack('<7I', *words))
        expect(session, struct.pack('<I', 2) + cookie)
        expect(count_address, bytes(4))
        if count <= 16:
            expect(policy, bytes(count * 12))
    sp, lr = 0x10006000, 0x10001001
    registers = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                 UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
                 UC_ARM_REG_R8, UC_ARM_REG_R12]
    for i, register in enumerate(registers):
        uc.reg_write(register, 0xabc000 + i)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, lr)
    uc.reg_write(UC_ARM_REG_PRIMASK, mask)

    def write(machine, access, address, size, value, user):
        if 0x200020a4 <= address and address + size <= 0x200020a4+(build/'ahb-state.bin').stat().st_size:
            assert machine.reg_read(UC_ARM_REG_PRIMASK) == 1
        else:
            assert sp - 80 <= address and address + size <= sp

    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    uc.emu_start(0x100832db, 0x100832de, count=5000)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x100832de
    assert uc.reg_read(UC_ARM_REG_PRIMASK) == mask
    assert uc.reg_read(UC_ARM_REG_SP) == sp - 24
    assert uc.reg_read(UC_ARM_REG_LR) == lr
    assert [uc.reg_read(r) for r in registers] == [0xabc000 + i for i in range(10)]
    assert bytes(uc.mem_read(sp - 24, 24)) == struct.pack('<6I', *range(0xabc004, 0xabc009), lr)
    assert bytes(uc.mem_read(0x20002000, 0x2000)) == bytes(expected)
