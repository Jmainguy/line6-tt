"""Offline fit only: does not prove quiescence, ownership, or safe activation."""
import re
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


def build(directory):
    directory.mkdir()
    subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                    '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                    '-fno-stack-protector', '-fstack-usage', '-mno-unaligned-access',
                    '-I', str(ROOT/'firmware'), '-c',
                    str(ROOT/'tests/reader_completion_ack_arm_probe.c'),
                    '-o', str(directory/'probe.o')], check=True)
    subprocess.run(['ld.lld', '--fatal-warnings', '-T',
                    str(ROOT/'tests/reader-completion-ack-probe.ld'),
                    str(directory/'probe.o'), '-o', str(directory/'probe.elf')], check=True)
    subprocess.run(['llvm-objcopy', '--dump-section',
                    f'.probe={directory}/probe.bin', str(directory/'probe.elf')], check=True)
    return directory


def test_ack_arm_shared_publisher(tmp_path):
    one, two = build(tmp_path/'one'), build(tmp_path/'two')
    data = (one/'probe.bin').read_bytes()
    assert data == (two/'probe.bin').read_bytes()
    assert len(data) == 224
    assert 0x2000dc00 - (0x2000d880 + len(data)) == 672
    layout = subprocess.check_output(['llvm-readelf', '-S', '-s', '-r',
                                      str(one/'probe.elf')], text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert (one/'probe.su').read_text().endswith('tt_probe_completion_ack\t24\tstatic\n')
    # Exactly one BL: local veneer loads Thumb 0x10089c85, then tail branches.
    dis = subprocess.check_output(['llvm-objdump', '-d', str(one/'probe.elf')], text=True)
    assert len(re.findall(r'\tbl\s', dis)) == 1
    assert re.search(r'2000d92c:.*\tbl\s+0x2000d954', dis)
    assert data[0xd4:0xde] == bytes.fromhex('49f6854cc1f2080c6047')
    assert data[0xde:] == bytes.fromhex('d4d4')  # section alignment padding
    # Barrier/read, publication, successful selected-bit W1C, barrier.
    assert data[0x9e:0xa2] == bytes.fromhex('bff35f8f')
    assert data[0xa6:0xa8] == bytes.fromhex('2968')
    assert data[0xac:0xba] == bytes.fromhex('00f012f820b12f600224bff34f8f')
    for offset, address in [(0xc4, 0x20003cac), (0xc8, 0x2000384c),
                            (0xcc, 0x20003ccc), (0xd0, 0x400061bc)]:
        assert int.from_bytes(data[offset:offset+4], 'little') == address
    actual = (combined('--with-usb-gap-flush')/'ahb-layout.txt').read_text()
    for address, name in [('10089c85', 'tt_probe_completion_publish'),
                          ('20003cac', 'tt_probe_submissions'),
                          ('2000384c', 'tt_probe_events'),
                          ('20003ccc', 'tt_probe_bindings')]:
        assert re.search(rf'{address}\s+\d+\s+\w+\s+GLOBAL.*\b{name}\b', actual)
