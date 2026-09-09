"""Merged reset revocation; actual callback addresses, callback bodies spied."""
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_cancel_lease_layout import verify_cancel_lease
from test_reader_reset_lease_hook import execute_reset_hook


def test_retained_reset_lease():
    one=combined('--with-live-diagnostics-reset-lease')
    two=combined('--with-live-diagnostics-reset-lease')
    verify_reset_lease(one,two)


def verify_reset_lease(one,two):
    verify_cancel_lease(one,two)
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm','--extern-only',str(one/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    assert symbols['tt_probe_usb_reset_lease_body']==0x1402ee60
    assert (one/'reset-intercept.bin').stat().st_size==76
    chunks={0x100125b6:(one/'usb_reset_patch.bin').read_bytes(),
        0x1001731c:(one/'ahb-code.bin').read_bytes(),
        0x1402ee60:(one/'reset-intercept.bin').read_bytes()}
    callbacks=tuple(symbols[n] for n in ('tt_probe_setup_observe_aligned','tt_probe_policy_revoke_aligned'))
    for phase in (0,1,2,3,4,5,0xffffffff):
        for mask in (0,1):
            for skew in (0,4):execute_reset_hook(chunks,phase,mask,skew,callbacks)
