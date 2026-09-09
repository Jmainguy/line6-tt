"""Real lease/writer vetoes; independent exclusion remains a fixture input."""
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_finish_terminal_layout import verify_finish_terminal
from test_metadata_cancel_retire_arm import execute_retirement


def test_retained_cancel_lease():
    one=combined('--with-live-diagnostics-cancel-lease')
    two=combined('--with-live-diagnostics-cancel-lease')
    verify_cancel_lease(one,two)


def verify_cancel_lease(one,two):
    verify_finish_terminal(one,two)
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm','--extern-only',str(one/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    entry=symbols['tt_metadata_cancel_retire_probe']
    assert entry==0x1402eb40
    addresses=tuple(symbols[n] for n in (
        'tt_metadata_epoch','tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
    chunks={entry:(one/'lifecycle-cancel_retire.bin').read_bytes(),
        symbols['tt_submission_valid']:(one/'shared-submission.bin').read_bytes()}
    for capture in (False,True):
        for fault in (None,'permission','truthy','context','status','task','range',
            'mask','handler','privilege','basepri','faultmask','prime','flush','active','complete',
            'event','owner','epoch','binding','record_serial','record_epoch','record_malformed',
            'private_serial','private_epoch','private_code','lease_idle','lease_failed','lease_epoch',
            'stock_writer','stock_saturated'):
            execute_retirement(chunks,fault,capture,private=True,addresses=addresses,entry=entry)
