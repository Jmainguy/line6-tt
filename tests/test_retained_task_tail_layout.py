"""Linked software tail/loop and real retirement/acquisition execution."""
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_lifecycle_layout import verify_retained
from test_reader_tail_to_next import execute_tail_next

def verify_tail(one,two):
    verify_retained(one,two)
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(one/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    layout=(one/'ahb-layout.txt').read_text()
    chunks={}
    for section,filename in (('task_tail_route','task-tail-route.bin'),
        ('task_loop_route','task-loop-route.bin'),('event_retire_guard','event-retire-guard.bin'),
        ('event_task','event-task.bin'),('event_code','event-code.bin')):
        a=int(re.search(r'\.'+section+r'\s+PROGBITS\s+([0-9a-f]+)',layout)[1],16)
        chunks[a]=(one/filename).read_bytes()
    assert symbols['tt_reader_task_tail_route']==0x1402ffbc
    assert 0<len(chunks[0x1402ffbc])<=68
    config=tuple(symbols[name] for name in ('tt_probe_events','tt_event_epoch',
        'tt_reader_task_tail_route','tt_reader_task_loop_route','tt_stock_event_wait','tt_stock_event_signal'))
    for previous in range(1,8):
        for epoch in (9,10):execute_tail_next(chunks,previous,epoch,config)

def test_retained_task_tail():
    verify_tail(combined('--with-live-diagnostics-task-tail'),
                combined('--with-live-diagnostics-task-tail'))
