"""Merged cleanup, terminal, queue acquisition and pinned stock dispatch."""
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_lifecycle_layout import verify_retained
from test_metadata_transfer_finish_arm import execute_finish


def test_retained_finish_terminal():
    one=combined('--with-live-diagnostics-finish-terminal')
    two=combined('--with-live-diagnostics-finish-terminal')
    verify_finish_terminal(one,two)


def verify_finish_terminal(one,two):
    verify_retained(one,two,private=True)
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(one/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    spans={name:int(a,16) for name,a in re.findall(
        r'\]\s+(\S+)\s+PROGBITS\s+([0-9a-f]+)',(one/'ahb-layout.txt').read_text())}
    chunks={spans['.'+name]:(one/('lifecycle-'+name+'.bin')).read_bytes()
        for name in ('finish_core','finish_checks','finish_resolve','finish_io')}
    for name in ('shared-submission','shared-controller'):
        chunks[spans['.'+name.replace('-','_')]]=(one/(name+'.bin')).read_bytes()
    chunks[spans['.finish_task_terminal']]=(one/'finish-task-terminal.bin').read_bytes()
    addresses=tuple(symbols[n] for n in (
        'tt_metadata_epoch','tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
    terminals=tuple(symbols[n] for n in ('tt_metadata_finish_task_terminal',
        'tt_metadata_transfer_finish_probe','tt_reader_task_loop_route','tt_reader_task_fault'))
    assert terminals[0]==0x1402f870
    for offset in (0,4):
        for fault in (None,'proof','mask','task','writer','cancel','epoch','event','out',
            'basepri','faultmask','unprivileged','context','in','in_error','out_error',
            'setup','prime_in','prime_out','flush_in','flush_out','active_in','active_out',
            'complete_in','complete_out','private_serial','private_epoch','private_code'):
            execute_finish(chunks,fault,addresses,private=True,terminal=True,
                stack_offset=offset,terminal_addresses=terminals)
    for section,filename in (('task_loop_route','task-loop-route.bin'),
        ('event_task','event-task.bin'),('event_code','event-code.bin')):
        chunks[spans['.'+section]]=(one/filename).read_bytes()
    assert symbols['tt_event_epoch']==symbols['tt_metadata_epoch']
    for offset in (0,4):
        for epoch in (9,10):
            execute_finish(chunks,None,addresses,private=True,terminal=True,
                stack_offset=offset,terminal_addresses=terminals,
                next_event=(epoch,symbols['tt_stock_event_wait'],symbols['tt_stock_event_signal'],
                    symbols['tt_reader_task_stale']))
