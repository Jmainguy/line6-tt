"""Combined offline fit; state is reserved but never invoked by a task hook."""
import re
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_task_arm import build as build_isolated
sys.path.insert(0, str(ROOT/'tools'))
from audit_reader_stack import audit
from stock_sleep_stack import verified_stock_sleep_stack


def combined(option):
    output = subprocess.check_output(
        ['bash', str(ROOT/'tools/build_ahb_state_probe.sh'), option], text=True)
    return Path(output.split('Offline state probe: ')[1].strip())


def test_cancel_combined_layout(tmp_path):
    baseline = combined('--with-vendor-hook')
    first = combined('--with-cancel-task')
    second = combined('--with-cancel-task')
    for name, size in [('ahb-code.bin', 3066), ('reader-code.bin', 852),
                       ('ahb-state.bin', 852),
                       ('ahb-experimental-code.bin', 4490), ('cancel-state.bin', 20)]:
        data = (first/name).read_bytes()
        assert len(data) == size and data == (second/name).read_bytes()
    # Existing near/second/state sections AND all installed hook bytes unchanged.
    for path in baseline.glob('*.bin'):
        if path.name == 'ahb-experimental-code.bin':
            continue
        assert path.read_bytes() == (first/path.name).read_bytes(), path.name
    ahb = (first/'ahb-experimental-code.bin').read_bytes()
    assert ahb[:4092] == (baseline/'ahb-experimental-code.bin').read_bytes()
    assert ahb[4092:] == build_isolated(tmp_path/'isolated')
    assert (first/'cancel-state.bin').read_bytes() == bytes(20)
    layout = (first/'ahb-layout.txt').read_text()
    assert re.search(r'\.cancel_state\s+PROGBITS\s+2000358c\s+\w+\s+000014', layout)
    assert re.search(r'2000358c\s+20\s+OBJECT.*tt_probe_cancel_state', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert 0x20004000 - (0x2000358c+20) == 2656
    frames = (first/'reader_cancel_task.su').read_text().splitlines()
    assert len(frames) == 1 and frames[0].endswith('\t24\tstatic')
    assert verified_stock_sleep_stack(ROOT) == 16
    report = audit(first, 'tt_probe_cancel_task_arm', ROOT)
    assert report['known_frame_subtotal_bytes'] == 40
    assert report['stock_sleep_subtree_bytes'] == 16
    assert report['unmeasured_boundaries'] == []
    assert report['complete_stack_bound'] is False
