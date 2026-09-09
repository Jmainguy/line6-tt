"""Offline link experiment only; does not authorize the USB SRAM candidate."""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_flush_arm import build


def test_owned_flush_fits_usb_gap_deterministically(tmp_path):
    one = build(tmp_path/'one', 'reader-flush-usb-gap-probe.ld')
    two = build(tmp_path/'two', 'reader-flush-usb-gap-probe.ld')
    for name in ('probe', 'flush_state'):
        assert (one/name).read_bytes() == (two/name).read_bytes()
    state = (one/'flush_state').read_bytes()
    assert state == bytes(36)
    code = (one/'probe').read_bytes()
    total = ((len(code)+3)&~3)+len(state)
    assert total <= 896
    layout = subprocess.check_output(['llvm-readelf','-S','-s','-r',str(one/'probe.elf')], text=True)
    assert re.search(r'\.probe\s+PROGBITS\s+2000d480', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    print(f'USB gap: code={len(code)}, state={len(state)}, total={total}, spare={896-total}')
