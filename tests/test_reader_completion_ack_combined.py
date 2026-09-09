"""Opt-in offline integration; no loader packaging or new active hooks."""
import re
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_completion_ack_arm import build
from scan_thumb_calls import branch_target


def test_combined_capture_preserves_baseline(tmp_path):
    baseline = combined('--with-usb-gap-flush')
    one = combined('--with-completion-ack')
    two = combined('--with-completion-ack')
    isolated = build(tmp_path/'isolated')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    code = (one/'completion-ack.bin').read_bytes()
    expected = bytearray((isolated/'probe.bin').read_bytes()[:0xd4])
    assert branch_target(0x2000d92c, *struct.unpack('<HH', code[0xac:0xb0])) == 0x20003d58
    assert branch_target(0x2000d92c, *struct.unpack('<HH', expected[0xac:0xb0])) == 0x2000d954
    expected[0xac:0xb0] = code[0xac:0xb0]
    assert code == expected
    assert len(code) == 212
    # Combined link reuses the existing ingress veneer, not a duplicate.
    ingress = (one/'completion-ingress.bin').read_bytes()
    assert ingress[-10:] == bytes.fromhex('49f6854cc1f2080c6047')
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.completion_ack\s+PROGBITS\s+2000d880\s+\w+\s+0000d4', layout)
    assert 0x2000dc00 - 0x2000d954 == 684
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert (one/'completion_ack.su').read_text().endswith('tt_probe_completion_ack\t24\tstatic\n')
