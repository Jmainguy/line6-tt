"""Private cancellation cleanup executed at its actual merged addresses."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_lifecycle_layout import verify_retained
from test_metadata_cancel_retire_arm import execute_retirement


def test_private_cancel_layout():
    one = combined('--with-live-diagnostics-private-cancel')
    two = combined('--with-live-diagnostics-private-cancel')
    verify_retained(one, two, private=True)
    symbols = {v[2]: int(v[0], 16) & ~1 for line in subprocess.check_output(
        ['llvm-nm', str(one/'ahb-state.elf')], text=True).splitlines()
        if len(v := line.split()) == 3}
    addresses = tuple(symbols[name] for name in (
        'tt_metadata_epoch', 'tt_probe_submissions', 'tt_probe_events', 'tt_probe_bindings'))
    chunks = {0x1402ec00: (one/'lifecycle-cancel_retire.bin').read_bytes(),
              0x1402db50: (one/'shared-submission.bin').read_bytes()}
    for capture in (False, True):
        for fault in (None, 'permission', 'truthy', 'context', 'status', 'task', 'range',
            'mask', 'handler', 'privilege', 'basepri', 'faultmask', 'prime', 'flush',
            'active', 'complete', 'event', 'owner', 'epoch', 'binding', 'record_serial',
            'record_epoch', 'record_malformed', 'private_serial', 'private_epoch', 'private_code'):
            execute_retirement(chunks, fault, capture, private=True, addresses=addresses)
