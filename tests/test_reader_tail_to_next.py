"""Real retire -> loop -> claim -> stock dispatch; stop before event handling."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_task_loop_connected import connected_tail
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('previous',range(1,8))
@pytest.mark.parametrize('next_epoch',[9,10])
def test_retirement_then_next_claim(connected_tail,previous,next_epoch):
    execute_tail_next(connected_tail,previous,next_epoch)

def execute_tail_next(connected_tail,previous,next_epoch,config=None):
    state,epoch_address,tail_entry,loop_entry,wait_entry,signal_entry=config or (
        0x20003000,0x20003100,0x1402d800,0x1402d100,0x100010a0,0x100010c0)
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402d000,0x3000)):uc.mem_map(a,n)
    for a,data in connected_tail.items():uc.mem_write(a,data)
    uc.mem_write(0x10012818,stock_bytes()(0x10012818,0x18))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n):return struct.unpack('<'+'I'*n,uc.mem_read(a,4*n))
    record,sp=0x10004e5c,0x10004e1c
    old=(1,9,previous);new=(2,next_epoch,1)
    put(state,*new);put(state+96,*old,2,0,1,0);put(record,*old)
    put(epoch_address,9);put(0x10007744,3);put(0x10004b5c,3)
    put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    uc.reg_write(UC_ARM_REG_R4,0x100059c4);uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_LR,0x100010e1)
    destinations=[];loops=[]
    def instruction(m,a,n,u):
        if a==loop_entry:
            loops.append(a)
            assert get(record,3)==(0,0,0) and get(state+96,3)==(0,0,0)
            assert get(state,3)==new and get(state+116,1)==(1,)
        elif a in (wait_entry,signal_entry):raise AssertionError('queued work must not wait or signal')
        elif a in (0x10012830,0x10001060,0x10001080):
            destinations.append(a);m.emu_stop()
    def write(m,access,a,n,v,u):
        if sp-384<=a and a+n<=sp:return
        assert (state<=a and a+n<=state+124) or (record<=a and a+n<=record+12)
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(tail_entry|1,0,count=3000)
    refused=previous in (2,3)
    assert destinations==[0x10001060 if refused else 0x10012830 if next_epoch==9 else 0x10001080]
    assert len(loops)==int(not refused)
    assert get(record,3)==(old if refused else new)
    assert get(state+96,3)==(old if refused else new)
    assert get(state+112,2)==((0,1) if refused else (1,0))
    assert get(state,3)==new
    assert get(0x10004b58,1)==(0xdeadbeef,) and get(0x10004b68,1)==(1,)
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==0
