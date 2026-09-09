"""Real queue claim/task admission/route; blocking stock wait remains modeled."""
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
def connected(tmp_path_factory):
    return build_connected(tmp_path_factory.mktemp('connected-task-loop'))

@pytest.fixture(scope='module')
def connected_tail(tmp_path_factory):
    return build_connected(tmp_path_factory.mktemp('connected-task-tail'),True)

def build_connected(d,with_tail=False):
    outputs=[]
    sources=['reader_task_loop_route.S','reader_event_task_entry.S',
             'reader_event_task.c','reader_event_pump_arm_probe.c']
    if with_tail:sources+=['reader_task_tail_route.S','reader_event_retire.c']
    for name in ('one','two'):
        objects=[]
        for source in sources:
            obj=d/(name+source+'.o');objects.append(str(obj))
            flags=['-DTT_BOUND_COMPLETIONS','-DTT_RETIRE_NAME=tt_probe_event_retire_guard',
                   '-DTT_RETIRE_SECTION=".event_retire_guard"'] if source=='reader_event_retire.c' else []
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
                '-I',str(ROOT/'firmware'),*flags,'-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
        elf=d/(name+'.elf')
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-task-loop-connected.ld'),
                        *objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','-u',str(elf)],text=True).strip()
        chunks={}
        sections=[('route',0x1402d100),('task',0x1402d200),('pump',0x1402d400)]
        if with_tail:sections += [('tail',0x1402d800),('guard',0x1402d900)]
        for section,address in sections:
            binary=d/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        outputs.append(chunks)
    assert outputs[0]==outputs[1]
    return outputs[0]

@pytest.mark.parametrize('event',range(1,8))
@pytest.mark.parametrize('scenario',['queued','stale','busy','failed','wrong_task','masked',
                                    'wait_then_event','wait_failure'])
def test_connected_claim_and_dispatch(connected,event,scenario):
    execute_connected(connected,event,scenario)

def execute_connected(connected,event,scenario,config=None):
    state,epoch_address,entry,wait_address,signal_address=config or (
        0x20003000,0x20003100,0x1402d100,0x100010a0,0x100010c0)
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x1402d000,0x1000)):
        uc.mem_map(a,n)
    for a,data in connected.items():uc.mem_write(a,data)
    uc.mem_write(0x10012818,stock_bytes()(0x10012818,0x18))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n=1):return struct.unpack('<'+'I'*n,uc.mem_read(a,4*n))
    record,sp=0x10004e5c,0x10004e1c
    put(epoch_address,9)
    put(0x10007744,4 if scenario=='wrong_task' else 3);put(0x10004b5c,3)
    put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    old=(77,8,3);put(record,*old)
    claimed=(1,8 if scenario=='stale' else 9,event)
    put(state,*claimed,2,10,1)
    put(state+108,2,0,2,int(scenario=='failed'))
    if scenario.startswith('wait_'):put(state+120,0);put(state+116,0)
    if scenario=='busy':put(state+96,*old)
    initial=bytes(uc.mem_read(state,124))
    uc.reg_write(UC_ARM_REG_R4,0x100059c4)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_LR,0x100010e1)
    uc.reg_write(UC_ARM_REG_PRIMASK,int(scenario=='masked'))
    dispatch=(0x10012830,0x10012e70,0x10012ef2,0x10012e1c,0x10012f64,0x10012f56,0x10012f5c)
    destinations=[];waits=[]
    def instruction(m,a,n,u):
        if a==wait_address:
            assert m.reg_read(UC_ARM_REG_R0)==0x10004b60
            assert m.reg_read(UC_ARM_REG_PRIMASK)==0
            assert get(record,3)==(0,0,0)
            waits.append(a)
            assert len(waits)==1
            if scenario=='wait_then_event':
                # Model publication while asleep. No IRQ/wake proof claimed.
                put(state,*claimed);put(state+116,1)
            m.reg_write(UC_ARM_REG_R0,int(scenario=='wait_failure'))
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==signal_address:raise AssertionError('claim path must not signal')
        elif a in (*dispatch,0x10001060,0x10001080):
            destinations.append(a);m.emu_stop()
    def write(m,access,a,n,v,u):
        if sp-384<=a and a+n<=sp:return
        assert (state<=a and a+n<=state+124) or (record<=a and a+n<=record+12)
        if state<=a<state+124:assert m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(entry|1,0,count=3000)
    expected=dispatch[event-1] if scenario in ('queued','wait_then_event') else 0x10001080 if scenario=='stale' else 0x10001060
    assert destinations==[expected]
    assert len(waits)==int(scenario.startswith('wait_'))
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_R4)==0x100059c4
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(scenario=='masked')
    assert get(0x10004b58)==(0xdeadbeef,) and get(0x10004b68)==(1,)
    if scenario in ('queued','stale','wait_then_event'):
        assert get(record,3)==claimed and get(state+96,3)==claimed
        assert get(state+112,2)==(1,0 if scenario=='wait_then_event' else 1)
        assert get(state+12,3)==(2,10,1)
    elif scenario=='wait_failure':
        assert get(record,3)==(0,0,0) and get(state+120)==(1,)
    else:
        assert get(record,3)==old and bytes(uc.mem_read(state,124))==initial
