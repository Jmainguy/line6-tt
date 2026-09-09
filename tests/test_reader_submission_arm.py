"""Isolated fit, not combined delivery or safe hardware admission."""
import re
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def build(directory):
    directory.mkdir()
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                    '-mthumb','-Oz','-ffreestanding','-fno-builtin',
                    '-fno-stack-protector','-fstack-usage','-mno-unaligned-access',
                    '-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests/reader_submission_arm_probe.c'),
                    '-o',str(directory/'probe.o')],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-submission-probe.ld'),
                    str(directory/'probe.o'),'-o',str(directory/'probe.elf')],check=True)
    for section in ('probe','submission_state'):
        subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={directory/section}',
                        str(directory/'probe.elf')],check=True)
    return directory


def test_submission_arm_fit(tmp_path):
    one,two=build(tmp_path/'one'),build(tmp_path/'two')
    for section in ('probe','submission_state'):
        assert (one/section).read_bytes()==(two/section).read_bytes()
    assert (one/'submission_state').read_bytes()==bytes(32)
    assert len((one/'probe').read_bytes())==516
    layout=subprocess.check_output(['llvm-readelf','-S','-s','-r',str(one/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert '200023e8' in layout
    assert re.search(r'\.probe\s+PROGBITS\s+20003aa8\s+\w+\s+000204',layout)
    assert re.search(r'\.submission_state\s+PROGBITS\s+20003cac\s+\w+\s+000020',layout)
    assert 0x20004000-0x20003ccc==820
    dis=subprocess.check_output(['llvm-objdump','-d',str(one/'probe.elf')],text=True)
    observer=dis.split('<tt_probe_submission_observe>:')[1].split('\n\n')[0]
    assert 'dmb\tsy' in observer
    assert not re.search(r'\sblx?\s',observer)
    assert not re.search(r'\s(str\w*|stm\w*)\s',observer)
    frames=(one/'probe.su').read_text()
    assert all(line.endswith('\tstatic') for line in frames.splitlines())
    costs={line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1])
           for line in frames.splitlines()}
    assert costs=={'tt_probe_submission_reserve':24,'tt_probe_submission_arm':24,
                   'tt_probe_submission_complete':16,'tt_probe_submission_release':24,
                   'tt_probe_submission_observe':20,'tt_submission_valid':16}
    print('code bytes:',len((one/'probe').read_bytes()),'state bytes: 32')
    print(frames)
