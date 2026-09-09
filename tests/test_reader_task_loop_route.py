"""Real route and stock table; event acquisition/lifecycle handlers are spies."""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture(scope='module')
def route(tmp_path_factory):
    d=tmp_path_factory.mktemp('task-loop-route');results=[]
    for name in ('one','two'):
        obj,elf,binary=[d/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-c',str(ROOT/'tests/reader_task_loop_route.S'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-task-loop-route.ld'),
                        str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','-u',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        results.append(binary.read_bytes())
    assert results[0]==results[1]
    return results[0]

@pytest.mark.parametrize('result',[1,2,3,4,0xffffffff])
@pytest.mark.parametrize('event',[0,1,2,3,4,5,6,7,8])
@pytest.mark.parametrize('retry',[False,True])
def test_task_loop_routes_claim_not_mailbox(route,result,event,retry):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x1402d000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x1402d100,route)
    uc.mem_write(0x10012818,stock_bytes()(0x10012818,0x18))
    record=struct.pack('<III',7,9,event)
    uc.mem_write(0x10004e5c,record)
    uc.mem_write(0x10004b58,struct.pack('<I',0xdeadbeef))
    uc.mem_write(0x10004b68,struct.pack('<I',1))
    sp=0x10004e1c
    seeds={UC_ARM_REG_R4:0x100059c4,UC_ARM_REG_R5:55,UC_ARM_REG_R6:66,
           UC_ARM_REG_R7:77,UC_ARM_REG_LR:0x100010a1}
    for r,v in seeds.items():uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_SP,sp)
    calls=[];dest=[]
    dispatch=(0x10012830,0x10012e70,0x10012ef2,0x10012e1c,0x10012f64,0x10012f56,0x10012f5c)
    def instruction(m,a,n,u):
        if a==0x10001040:
            assert m.reg_read(UC_ARM_REG_SP)%8==0
            assert (m.reg_read(UC_ARM_REG_R0),m.reg_read(UC_ARM_REG_R1))==(0x100059c4,0x10004e5c)
            answer=0 if retry and not calls else result
            calls.append(answer)
            for r in (UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12):m.reg_write(r,0xcccccccc)
            m.reg_write(UC_ARM_REG_R0,answer)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a in (*dispatch,0x10001060,0x10001080):
            dest.append(a);m.emu_stop()
    def write(m,access,a,n,v,u):assert sp-32<=a and a+n<=sp
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(0x1402d101,0,count=300)
    expected=dispatch[event-1] if result==1 and 1<=event<=7 else 0x10001080 if result==3 else 0x10001060
    assert dest==[expected] and calls==([0,result] if retry else [result])
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert all(uc.reg_read(r)==v for r,v in seeds.items())
    assert bytes(uc.mem_read(0x10004e5c,12))==record
    assert bytes(uc.mem_read(0x10004b58,4))==struct.pack('<I',0xdeadbeef)
    assert bytes(uc.mem_read(0x10004b68,4))==struct.pack('<I',1)
