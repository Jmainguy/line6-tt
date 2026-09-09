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
    for source,name in [('reader_event_pump_arm_probe.c','pump'),
                        ('reader_event_pump_entry.S','entry')]:
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                        '-mthumb','-Oz','-ffreestanding','-fno-builtin',
                        '-fno-stack-protector','-fstack-usage','-mno-unaligned-access',
                        '-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests'/source),
                        '-o',str(directory/(name+'.o'))],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-event-pump-probe.ld'),
                    str(directory/'entry.o'),str(directory/'pump.o'),
                    '-o',str(directory/'probe.elf')],check=True)
    for section in ('probe','events_state'):
        subprocess.run(['llvm-objcopy','--dump-section',
                        f'.{section}={directory/section}',str(directory/'probe.elf')],check=True)
    return directory


def test_event_pump_arm_fit(tmp_path):
    first,second=build(tmp_path/'one'),build(tmp_path/'two')
    for section in ('probe','events_state'):
        assert (first/section).read_bytes()==(second/section).read_bytes()
    assert (first/'events_state').read_bytes()==bytes(124)
    code=(first/'probe').read_bytes()
    assert len(code)==684
    assert 2656-len(code)-124==1848
    layout=subprocess.check_output(['llvm-readelf','-S','-s','-r',str(first/'probe.elf')],text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert '100165cf' in layout and '1001657b' in layout
    assert re.search(r'\.events_state\s+PROGBITS',layout)
    assert re.search(r'\.events_state\s+PROGBITS\s+2000384c',layout)
    frames=(first/'pump.su').read_text().splitlines()
    assert frames and all(line.endswith('\tstatic') for line in frames)
    costs={line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1]) for line in frames}
    assert costs=={'tt_probe_event_post_arm':24,'tt_probe_event_next_arm':24,
                   'tt_probe_event_finish_arm':16,'tt_events_valid':0,
                   'signal_event':24,'wait_event':8}
    for offset in (0,20,40):
        assert code[offset:offset+12]==bytes.fromhex('10b56c46ec462cf0070ce546')
        assert code[offset+16:offset+20]==bytes.fromhex('a54610bd')
    def raw(address,size):
        return code[address-0x200035a0:address-0x200035a0+size]
    # Signal scan and stock traversal share saved mask r8 until return.
    assert raw(0x200037b6,6)==bytes.fromhex('eff3108872b6')
    assert raw(0x200037fc,8)==bytes.fromhex('bff35f8f88f31088')
    assert branch_target(0x2000380c,*struct.unpack('<HH',raw(0x2000380c,4)))==0x20003838
    assert raw(0x20003838,10)==bytes.fromhex('46f2cf5cc1f2010c6047')
    assert branch_target(0x20003828,*struct.unpack('<HH',raw(0x20003828,4)))==0x20003842
    assert raw(0x20003842,10)==bytes.fromhex('46f27b5cc1f2010c6047')
    assert raw(0x20003834,4)==struct.pack('<I',0x10004b60)
    # Both stock return values use ==0, not C truthiness (stock success is 0).
    assert raw(0x20003810,6)==bytes.fromhex('b0fa80f04009')
    assert raw(0x2000382c,6)==bytes.fromhex('b0fa80f04009')
    # Pending path restores mask and returns 2 without any output stores.
    assert raw(0x20003696,14)==bytes.fromhex('0020bff35f8f80f310880226ede7')
    # Clearing the private copy occurs only on the EMPTY branch before wait.
    assert raw(0x2000371c,6)==bytes.fromhex('c5e90066ae60')
