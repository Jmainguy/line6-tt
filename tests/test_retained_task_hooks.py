"""Combined-symbol hook overlay through actual frame, loop and event5 tail.

Offline only. RTOS task start is a fixture boundary; fault/stale bodies and
real task creation/IRQ scheduling are not executed or authorized.
"""
import re
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'));sys.path.insert(0,str(ROOT/'tools'))
from test_reader_cancel_combined import combined
from test_reader_stock_mask import stock_bytes
from build_task_lifecycle_hooks import hooks


@pytest.fixture(scope='module')
def linked():
    return load_linked(combined('--with-live-diagnostics-reset-lease'))


def load_linked(folder):
    symbols={v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(folder/'ahb-state.elf')],text=True).splitlines() if len(v:=row.split())==3}
    layout=(folder/'ahb-layout.txt').read_text();chunks={}
    for section,name in (('event_frame','event-frame.bin'),('task_loop_route','task-loop-route.bin'),
        ('task_tail_route','task-tail-route.bin'),('event_retire_guard','event-retire-guard.bin'),
        ('event_task','event-task.bin'),('event_code','event-code.bin')):
        address=int(re.search(r'\.'+section+r'\s+PROGBITS\s+([0-9a-f]+)',layout)[1],16)
        chunks[address]=(folder/name).read_bytes()
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    patches=hooks(image,*[symbols[n] for n in ('tt_probe_event_frame_entry','tt_reader_task_loop_route','tt_reader_task_tail_route')])
    return symbols,chunks,patches


@pytest.mark.parametrize('scenario',['queued','stale','wrong_task','masked'])
def test_real_frame_loop_and_patched_tail(linked,scenario):
    s,chunks,patches=linked
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402d000,0x3000)):
        uc.mem_map(a,n)
    uc.mem_write(0x10012800,stock_bytes()(0x10012800,0x770))
    for a,data in {**chunks,**patches}.items():uc.mem_write(a,data)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    state=s['tt_probe_events'];record=0x10004e5c
    put(state,1,8 if scenario=='stale' else 9,5,2,9,4)
    put(state+108,2,0,2,0);put(s['tt_event_epoch'],9)
    put(0x10007744,4 if scenario=='wrong_task' else 3);put(0x10004b5c,3)
    put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    uc.mem_write(record,b'\xa5'*12)
    initial_state=bytes(uc.mem_read(state,124))
    entry=struct.unpack('<I',patches[0x10013068])[0]
    visited=[]
    def code(m,a,n,user):
        if a in (s['tt_stock_event_wait'],s['tt_stock_event_signal']):
            raise AssertionError('queued events must not require wait/signal')
        if a in (0x1001280c,0x10012f64):visited.append(a)
        if a in (0x10012e1c,s['tt_reader_task_fault'],s['tt_reader_task_stale']):m.emu_stop()
    def write(m,access,a,n,v,user):
        assert (0x10004b6c<=a and a+n<=0x10004e6c) or (state<=a and a+n<=state+124)
        if state<=a<state+124:assert m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_SP,0x10004e6c),
                (UC_ARM_REG_LR,0x10000001),(UC_ARM_REG_PRIMASK,int(scenario=='masked'))):uc.reg_write(r,v)
    uc.emu_start(entry,0,count=5000)
    target=0x10012e1c if scenario=='queued' else s['tt_reader_task_stale'] if scenario=='stale' else s['tt_reader_task_fault']
    assert uc.reg_read(UC_ARM_REG_PC)==target
    assert uc.reg_read(UC_ARM_REG_SP)==0x10004e1c
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(scenario=='masked')
    assert uc.reg_read(UC_ARM_REG_R4)==0x100059c4
    assert bytes(uc.mem_read(record+12,4))==struct.pack('<I',0x10000001)
    assert bytes(uc.mem_read(0x10004b58,4))==struct.pack('<I',0xdeadbeef)
    assert bytes(uc.mem_read(0x10004b68,4))==struct.pack('<I',1)
    assert visited==([0x1001280c,0x10012f64] if scenario=='queued' else [0x1001280c])
    if scenario=='queued':
        assert bytes(uc.mem_read(record,12))==struct.pack('<3I',2,9,4)
        assert bytes(uc.mem_read(state+96,28))==struct.pack('<7I',2,9,4,2,2,0,0)
    elif scenario in ('wrong_task','masked'):
        assert bytes(uc.mem_read(state,124))==initial_state
        assert bytes(uc.mem_read(record,12))==b'\xa5'*12
    else:
        assert bytes(uc.mem_read(record,12))==struct.pack('<3I',1,8,5)
        assert bytes(uc.mem_read(state+96,28))==struct.pack('<7I',1,8,5,2,1,1,0)
