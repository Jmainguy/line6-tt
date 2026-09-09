"""Initializer internal ARM fit; excludes future caller admission costs."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(directory):
    directory.mkdir()
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
        '-mthumb','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
        '-fstack-usage','-mno-unaligned-access','-I',str(ROOT/'firmware'),
        '-c',str(ROOT/'tests/reader_flush_begin_arm_probe.c'),
        '-o',str(directory/'begin.o')],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-flush-begin-probe.ld'),
        str(directory/'begin.o'),'-o',str(directory/'probe.elf')],check=True)
    subprocess.run(['llvm-objcopy','--dump-section',f'.probe={directory/"probe.bin"}',
        str(directory/'probe.elf')],check=True)
    return directory


def test_internal_initializer_arm_fit(tmp_path):
    one, two = build(tmp_path/'one'), build(tmp_path/'two')
    code = (one/'probe.bin').read_bytes()
    assert code == (two/'probe.bin').read_bytes()
    assert len(code) == 280
    layout = subprocess.check_output(['llvm-readelf','-S','-s','-r',str(one/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert '2000d694' in layout and '20003cac' in layout
    dis = subprocess.check_output(['llvm-objdump','-d',str(one/'probe.elf')],text=True)
    assert not re.search(r'\sblx?\s',dis)  # no runtime memcpy or hidden library dependency
    frames = (one/'begin.su').read_text()
    assert all(line.endswith('\tstatic') for line in frames.splitlines())
    assert frames.strip().endswith('\t36\tstatic')
    print('initializer bytes:', len(code), 'spare:', 652-len(code))
    print(frames)
