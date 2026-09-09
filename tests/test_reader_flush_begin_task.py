"""Offline task admission ABI/disassembly, not live scheduling proof."""
import re
import subprocess
import struct
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target


def build(directory):
    directory.mkdir()
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
        '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-fstack-usage',
        '-mno-unaligned-access','-I',str(ROOT/'firmware'),'-c',
        str(ROOT/'tests/reader_flush_begin_task.c'),'-o',str(directory/'task.o')],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-flush-begin-task-probe.ld'),
        str(directory/'task.o'),'-o',str(directory/'probe.elf')],check=True)
    subprocess.run(['llvm-objcopy','--dump-section',f'.probe={directory/"probe.bin"}',
        str(directory/'probe.elf')],check=True)
    return directory


def test_task_begin_admission(tmp_path):
    one,two=build(tmp_path/'one'),build(tmp_path/'two')
    code=(one/'probe.bin').read_bytes()
    assert code==(two/'probe.bin').read_bytes()
    assert len(code)==128
    dis=subprocess.check_output(['llvm-objdump','-d',str(one/'probe.elf')],text=True)
    for register in ('ipsr','control','basepri','faultmask','primask'):
        assert register in dis
    assert 'cpsie' not in dis
    assert branch_target(0x20003ee8,*struct.unpack('<HH',code[92:96]))==0x20003d74
    assert dis.index('cpsid')<dis.index('\tbl\t')<dis.index('msr')
    # Saved-register frame is 32 bytes. Load incoming fifth argument at old
    # SP and forward now/timeout/steps on the aligned outgoing stack.
    assert code[78:92]==bytes.fromhex('08 9e 24 68 3f 68 02 96 cd e9 00 73 23 46')
    assert (one/'task.su').read_text().strip().endswith('\t32\tstatic')
    for literal in ('0x10007744','0x10004b5c','0x200023e8','0x10000008'):
        assert literal in dis
    layout=subprocess.check_output(['llvm-readelf','-s','-r',str(one/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    print('adapter bytes:',len(code))
    print((one/'task.su').read_text())
