"""Combined offline USB-gap fit; no callback, loader or live authorization."""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_flush_arm import build
from test_reader_flush_begin_arm import build as build_begin
from test_reader_flush_begin_task import build as build_task
from test_reader_flush_begin_entry import build as build_entry
from scan_thumb_calls import branch_target


def test_combined_flush_preserves_previous_binaries(tmp_path):
    baseline = combined('--with-completion')
    one = combined('--with-usb-gap-flush')
    two = combined('--with-usb-gap-flush')
    isolated = build(tmp_path/'isolated', 'reader-flush-usb-gap-probe.ld')
    isolated_begin = build_begin(tmp_path/'begin')
    isolated_task = build_task(tmp_path/'task')
    isolated_entry = build_entry(tmp_path/'entry')
    assert (one/'flush-begin-entry.bin').read_bytes() == (isolated_entry/'probe.bin').read_bytes()
    assert (one/'flush-begin-task.bin').read_bytes() == (isolated_task/'probe.bin').read_bytes()
    assert (one/'flush-begin.bin').read_bytes() == (isolated_begin/'probe.bin').read_bytes()
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    code = (one/'usb-gap-flush.bin').read_bytes()
    expected = bytearray((isolated/'probe').read_bytes()[:-10])
    # Combined link reuses the existing AHB sleep veneer rather than emitting
    # another ten-byte veneer; only that BL and own-state literal change.
    assert branch_target(0x2000D4D2, *struct.unpack('<HH', code[82:86])) == 0x20003580
    assert branch_target(0x2000D4D2, *struct.unpack('<HH', expected[82:86])) == 0x2000D694
    expected[82:86] = code[82:86]
    expected = expected.replace(struct.pack('<I', 0x2000D6A0), struct.pack('<I', 0x2000D694))
    assert code == expected
    assert (one/'usb-gap-flush-state.bin').read_bytes() == bytes(36)
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.usb_gap_flush\s+PROGBITS\s+2000d480\s+\w+\s+000214', layout)
    assert re.search(r'\.flush_state\s+PROGBITS\s+2000d694\s+\w+\s+000024', layout)
    assert re.search(r'\.flush_begin\s+PROGBITS\s+20003d74\s+\w+\s+000118', layout)
    assert 0x20004000-0x20003e8c == 372
    assert re.search(r'\.flush_begin_task\s+PROGBITS\s+20003e8c\s+\w+\s+000080', layout)
    assert 0x20004000-0x20003f0c == 244
    assert re.search(r'\.flush_begin_entry\s+PROGBITS\s+20003f0c\s+\w+\s+00001e', layout)
    assert 0x20004000-0x20003f2a == 214
    assert re.search(r'20003cac\s+32\s+OBJECT\s+GLOBAL.*tt_probe_submissions', layout)
    assert re.search(r'200023e8\s+0\s+NOTYPE\s+GLOBAL.*tt_flush_epoch', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert 0x2000D800-0x2000D6B8 == 328
