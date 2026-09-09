import re
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def build(directory, linker='reader-flush-probe.ld'):
    directory.mkdir()
    for source,name in [('reader_flush_arm_probe.c','flush'),('reader_flush_entry.S','entry')]:
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                        '-mthumb','-Oz','-ffreestanding','-fno-builtin',
                        '-fno-stack-protector','-fstack-usage','-mno-unaligned-access',
                        '-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests'/source),
                        '-o',str(directory/(name+'.o'))],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests'/linker),
                    str(directory/'entry.o'),str(directory/'flush.o'),'-o',str(directory/'probe.elf')],check=True)
    for section in ('probe','flush_state'):
        subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={directory/section}',
                        str(directory/'probe.elf')],check=True)
    return directory


def test_commanded_flush_arm(tmp_path):
    one,two=build(tmp_path/'one'),build(tmp_path/'two')
    for section in ('probe','flush_state'):
        assert (one/section).read_bytes()==(two/section).read_bytes()
    assert (one/'flush_state').read_bytes()==bytes(36)
    assert len((one/'probe').read_bytes())==542
    assert (one/'probe').read_bytes()[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    layout=subprocess.check_output(['llvm-readelf','-S','-s','-r',str(one/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert re.search(r'\.probe\s+PROGBITS\s+20003d74\s+\w+\s+00021e',layout)
    assert re.search(r'\.flush_state\s+PROGBITS\s+20003f94\s+\w+\s+000024',layout)
    assert 0x20004000-0x20003fb8==72
    dis=subprocess.check_output(['llvm-objdump','-d',str(one/'probe.elf')],text=True)
    body=dis.split('<tt_probe_flush_task>:')[1].split('\n\n')[0]
    for register in ('ipsr','control','basepri','faultmask','primask'):
        assert register in body
    assert 'cpsie' not in body
    assert body.index('msr')<body.index('<__Thumbv7ABSLongThunk_tt_stock_cancel_sleep>')
    assert 'dsb\tsy' in body and 'dmb\tsy' in body
    for address in ('0x10007744','0x10004b5c','0x200023e8'):
        assert address in body
    assert (one/'flush.su').read_text().strip().endswith('\t24\tstatic')
    print('code bytes:',len((one/'probe').read_bytes()))
    print((one/'flush.su').read_text())
