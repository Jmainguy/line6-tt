"""Isolated ARM cost/ABI evidence; no firmware packaging or live execution."""
import subprocess
import struct
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from scan_thumb_calls import branch_target


def build(directory):
    directory.mkdir()
    for source, name in [('reader_cancel_task_arm_probe.c', 'task'),
                         ('reader_cancel_task_entry.S', 'entry')]:
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                        '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                        '-fno-stack-protector', '-fstack-usage',
                        '-mno-unaligned-access', '-I', str(ROOT/'firmware'),
                        '-c', str(ROOT/'tests'/source), '-o',
                        str(directory/(name+'.o'))], check=True)
    subprocess.run(['ld.lld', '-T', str(ROOT/'tests/reader-cancel-task-probe.ld'),
                    str(directory/'entry.o'), str(directory/'task.o'),
                    '-o', str(directory/'probe.elf')], check=True)
    subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.probe',
                    str(directory/'probe.elf'), str(directory/'probe.bin')], check=True)
    return (directory/'probe.bin').read_bytes()


def test_cancel_task_arm_cost(tmp_path):
    first, second = tmp_path/'first', tmp_path/'second'
    code = build(first)
    assert code == build(second)
    assert len(code) == 398
    layout = subprocess.check_output(['llvm-readelf', '-r', '-s',
                                     str(first/'probe.elf')], text=True)
    assert 'There are no relocations' in layout
    assert '100168ad' in layout
    dis = subprocess.check_output(['llvm-objdump', '-d',
                                  str(first/'probe.elf')], text=True)
    # All C calls enter with 8-byte alignment, original SP restored on exit.
    assert code[:12] == bytes.fromhex('10b56c46ec462cf0070ce546')
    assert code[16:20] == bytes.fromhex('a54610bd')
    def raw(address, size):
        return code[address-0x200033fc:address-0x200033fc+size]
    assert branch_target(0x20003408, *struct.unpack('<HH', raw(0x20003408, 4))) == 0x20003410
    # Pending path: zero saved mask, barrier, restore, argument 1, stock call.
    assert raw(0x2000355c, 12) == bytes.fromhex('0024bff35f8f84f310880120')
    assert branch_target(0x20003568, *struct.unpack('<HH', raw(0x20003568, 4))) == 0x20003580
    assert raw(0x20003580, 10) == bytes.fromhex('46f6ad0cc1f2010c6047')
    # Outer-masked entry restores its original token rather than enabling IRQs.
    assert raw(0x2000343e, 6) == bytes.fromhex('eff3108272b6')
    assert raw(0x2000344a, 8) == bytes.fromhex('bff35f8f82f31088')
    # Exactly fixed tick and EP0 register-base literals; write is bit zero only.
    assert raw(0x20003578, 8) == struct.pack('<II', 0x10000008, 0x400061b0)
    assert raw(0x20003550, 12) == bytes.fromhex('0120bff35f8f5060bff34f8f')
    # IPSR / nPRIV / null arguments reject before CPSID or state/MMIO access.
    assert raw(0x20003412, 28) == bytes.fromhex(
        'eff30583eff3148213b102242046f8bd02240029fad012f00102f7d1')
    assert raw(0x2000342e, 16) == bytes.fromhex('eff31182eff313831a43f1d10028efd0')
    # Task identity checked under PRIMASK before epoch dereference.
    assert raw(0x20003454, 18) == bytes.fromhex('464a474b12681b680f2a57d89a4255d10968')
    assert raw(0x20003570, 8) == struct.pack('<II', 0x10007744, 0x10004b5c)
    assert 'primask' in dis and 'cpsid i' in dis
    assert 'dmb' in dis and 'dsb' in dis
    frames = (first/'task.su').read_text().splitlines()
    assert len(frames) == 1 and frames[0].endswith('tt_probe_cancel_task_arm\t24\tstatic')
