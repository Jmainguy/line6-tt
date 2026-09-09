"""Combined task-loop placement and real queue/task execution; no stock hook."""
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_retained_lifecycle_layout import verify_retained
from test_reader_task_loop_connected import execute_connected

def verify_loop(base,one,two):
    verify_retained(one,two)
    before={p.name:p.read_bytes() for p in base.glob('*.bin')}
    after={p.name:p.read_bytes() for p in one.glob('*.bin')}
    assert set(after)-set(before)=={'task-loop-route.bin'}
    for name,data in before.items():assert after[name]==data,name
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(one/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    assert symbols['tt_reader_task_loop_route']==0x10017ebc
    assert len(after['task-loop-route.bin'])<=112
    layout=(one/'ahb-layout.txt').read_text()
    chunks={0x10017eb4:after['task-loop-route.bin']}
    for section,filename in (('event_task','event-task.bin'),('event_code','event-code.bin')):
        a=int(re.search(r'\.'+section+r'\s+PROGBITS\s+([0-9a-f]+)',layout)[1],16)
        chunks[a]=after[filename]
    config=(symbols['tt_probe_events'],symbols['tt_event_epoch'],symbols['tt_reader_task_loop_route'],
            symbols['tt_stock_event_wait'],symbols['tt_stock_event_signal'])
    for event in range(1,8):
        for scenario in ('queued','stale','busy','failed','wrong_task','masked','wait_then_event','wait_failure'):
            execute_connected(chunks,event,scenario,config)

def test_retained_task_loop():
    verify_loop(combined('--with-live-diagnostics-lifecycle'),
                combined('--with-live-diagnostics-task-loop'),
                combined('--with-live-diagnostics-task-loop'))
