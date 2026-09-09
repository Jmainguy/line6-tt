"""Execute the linked initial-policy wrapper; no device access or packaging."""
import struct
import subprocess
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]


def build():
    output = subprocess.check_output(
        ['bash', str(ROOT / 'tools/build_ahb_state_probe.sh'), '--with-root-lifetime'],
        text=True)
    path = Path(output.split('Offline state probe: ')[1].strip())
    symbols = {parts[2]: int(parts[0], 16) & ~1
               for line in subprocess.check_output(['llvm-nm', path/'ahb-state.elf'], text=True).splitlines()
               if len(parts := line.split()) == 3}
    return path, symbols


def execute(path, symbols, stock_result=0, fault=None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base, size in ((0x10000000, 0x20000), (0x10080000, 0xa000),
                       (0x20002000, 0x3000)):
        uc.mem_map(base, size)
    for address, name in ((0x10089930, 'reader-code.bin'),
                          (0x200020a4, 'ahb-state.bin'),
                          (0x20002400, 'ahb-experimental-code.bin'),
                          (0x10086a82, 'service_policy_patch.bin')):
        uc.mem_write(address, (path/name).read_bytes())

    lifecycle = symbols['tt_probe_state']
    session = symbols['tt_probe_session']
    policy = symbols['tt_probe_policy']
    count = symbols['tt_probe_policy_count']
    journal = symbols['tt_probe_transaction.0']
    uc.mem_write(lifecycle, bytes(28))
    uc.mem_write(session, bytes(20))
    uc.mem_write(policy, bytes(16*12))
    uc.mem_write(count, bytes(4))
    uc.mem_write(journal, bytes(16))

    root = 0x10004368
    uc.mem_write(0x100041b0, struct.pack('<I', root))
    # Root service record: key, object, descriptors, capacity, count.
    uc.mem_write(0x100162c4, struct.pack('<5I', 0xffffffff, root,
                                        0x10006940, 8, 8))
    uc.mem_write(root, struct.pack('<4I', 0x10003f60, 0x00314000,
                                   0, 0xffffffff))
    descriptors = [
        (0x25d,3,1,0,0x3f800000), (0x399,1,2,0,0),
        (0x25f,2,3,0,1), (0x260,3,4,0,0x3f800000),
        (0x39a,1,5,0,0), (0x39b,1,6,0,0),
        (0x261,1,7,0,0), (0x262,3,8,0,0x3f800000),
    ]
    wire = bytearray().join(struct.pack('<IB3xIII', *item) for item in descriptors)
    if fault == 'descriptor':
        wire[20] ^= 1
    uc.mem_write(0x10006940, bytes(wire))
    if fault == 'used':
        uc.mem_write(session, struct.pack('<I', 1) + bytes(range(1,17)))
    elif fault == 'pointer':
        uc.mem_write(0x100162cc, struct.pack('<I', 0x10006954))

    stop = 0x10086a86

    recent, checkpoints = [], {}
    def hook(machine, address, size, _):
        recent.append(address)
        if len(recent) > 12:
            recent.pop(0)
        if address in tuple(symbols['tt_probe_service_init_and_policy'] + x
                            for x in (0x96,0xa4,0xa8,0xaa,0xae,0xb0,0xb2,0xb4,0xb6)):
            checkpoints[hex(address)] = tuple(machine.reg_read(reg) for reg in
                                              (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                               UC_ARM_REG_R2, UC_ARM_REG_R3,
                                               UC_ARM_REG_R4, UC_ARM_REG_R7,
                                               UC_ARM_REG_R8, UC_ARM_REG_R9))
        if address == symbols['__Thumbv7ABSLongThunk_tt_stock_service_init']:
            machine.reg_write(UC_ARM_REG_R0, stock_result & 0xffffffff)
            # Modeled leaf return to the linked wrapper's post-BL instruction.
            machine.reg_write(UC_ARM_REG_PC,
                              symbols['tt_probe_service_init_and_policy'] + 11)
        elif address == stop:
            machine.emu_stop()
    uc.hook_add(UC_HOOK_CODE, hook)
    uc.reg_write(UC_ARM_REG_SP, 0x20004ff0)
    uc.reg_write(UC_ARM_REG_LR, 0x10001001)
    uc.reg_write(UC_ARM_REG_PRIMASK, 0)
    try:
        uc.emu_start(0x10086a83, stop+2, count=10000)
    except Exception as error:
        raise AssertionError(f"execution failed at {uc.reg_read(UC_ARM_REG_PC):#x}; "
                             f"recent={[hex(x) for x in recent]}; checkpoints={checkpoints}") from error
    return (uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_PRIMASK),
            struct.unpack('<I', uc.mem_read(count,4))[0],
            struct.unpack('<15I', uc.mem_read(policy,60)))


def test_linked_initial_policy_success_and_fail_closed_paths():
    path, symbols = build()
    result, mask, count, words = execute(path, symbols)
    assert (result, mask, count) == (0, 0, 5)
    assert words == (0x00314000,2,1, 0x00314000,5,1,
                     0x00314000,6,1, 0x00314000,7,1,
                     0x00314000,3,1)
    for stock_result, fault in ((-21,None), (0,'descriptor'),
                                (0,'used'), (0,'pointer')):
        result, mask, count, words = execute(path, symbols, stock_result, fault)
        assert result == (stock_result & 0xffffffff)
        assert mask == 0 and count == 0 and words == (0,)*15
