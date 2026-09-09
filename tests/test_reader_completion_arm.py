"""Isolated completion binding, not a live-safe entry or combined artifact."""
import re
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


def build(directory):
    directory.mkdir()
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                    '-mthumb','-Oz','-ffreestanding','-fno-builtin',
                    '-fno-stack-protector','-fstack-usage','-mno-unaligned-access',
                    '-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests/reader_completion_arm_probe.c'),
                    '-o',str(directory/'probe.o')],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-completion-probe.ld'),
                    str(directory/'probe.o'),'-o',str(directory/'probe.elf')],check=True)
    for section in ('probe','completion_state'):
        subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={directory/section}',
                        str(directory/'probe.elf')],check=True)
    return directory


def test_completion_arm_fit(tmp_path):
    one,two=build(tmp_path/'one'),build(tmp_path/'two')
    for section in ('probe','completion_state'):
        assert (one/section).read_bytes()==(two/section).read_bytes()
    assert (one/'completion_state').read_bytes()==bytes(8)
    assert len((one/'probe').read_bytes())==618
    layout=subprocess.check_output(['llvm-readelf','-S','-s','-r',str(one/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert re.search(r'20003cac\s+0\s+NOTYPE\s+GLOBAL.*tt_probe_submissions',layout)
    assert re.search(r'2000384c\s+0\s+NOTYPE\s+GLOBAL.*tt_probe_events',layout)
    assert re.search(r'\.probe\s+PROGBITS\s+20003ccc\s+\w+\s+00026a',layout)
    assert re.search(r'\.completion_state\s+PROGBITS\s+20003f38\s+\w+\s+000008',layout)
    assert 0x20004000-0x20003f40==192
    # Ensure isolated aliases still match the real preceding variant's objects.
    preceding=combined('--with-submission')
    actual=(preceding/'ahb-layout.txt').read_text()
    assert re.search(r'20003cac\s+32\s+OBJECT\s+GLOBAL.*tt_probe_submissions',actual)
    assert re.search(r'2000384c\s+124\s+OBJECT\s+GLOBAL.*tt_probe_events',actual)
    frames=(one/'probe.su').read_text()
    assert all(line.endswith('\tstatic') for line in frames.splitlines())
    costs={line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1])
           for line in frames.splitlines()}
    assert costs=={'tt_probe_completion_publish':24,'tt_probe_completion_resolve':0,
                   'tt_completion_resolve':24,'tt_probe_completion_retire':32,
                   'tt_events_valid':0,'tt_submission_valid':8}
    print('code bytes:',len((one/'probe').read_bytes()),'state bytes: 8')
    print(frames)
