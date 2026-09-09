"""Real tail plus bound-completion-aware retirement; no DMA/scheduler model."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture(scope='module')
def tail(tmp_path_factory):
    d=tmp_path_factory.mktemp('task-tail');results=[]
    for name in ('one','two'):
        objects=[]
        for source in ('reader_task_tail_route.S','reader_event_retire.c'):
            obj=d/(name+source+'.o');objects.append(str(obj))
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
                '-I',str(ROOT/'firmware'),'-DTT_BOUND_COMPLETIONS',
                '-DTT_RETIRE_NAME=tt_probe_event_retire_guard',
                '-DTT_RETIRE_SECTION=".event_retire_guard"',
                '-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
        elf=d/(name+'.elf')
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-task-tail-route.ld'),
                        *objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','-u',str(elf)],text=True).strip()
        chunks={}
        for section,address in (('tail',0x1402d100),('guard',0x1402d200)):
            binary=d/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        results.append(chunks)
    assert results[0]==results[1]
    return results[0]

@pytest.mark.parametrize('event',range(1,8))
@pytest.mark.parametrize('fault',[None,'serial','epoch','code','busy_task','mask','failed','empty'])
def test_tail_retires_exact_software_claim(tail,event,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x1402d000,0x1000)):uc.mem_map(a,n)
    for a,data in tail.items():uc.mem_write(a,data)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    state,record,sp=0x20003000,0x10004e5c,0x10004e1c
    put(state,8,10,1)  # future event must remain untouched
    put(state+96,7,9,event,8,0,1,int(fault=='failed'))
    put(record,6 if fault=='serial' else 7,8 if fault=='epoch' else 9,
        8 if fault=='code' else event)
    if fault=='empty':put(state+96,0,0,0)
    put(0x10007744,4 if fault=='busy_task' else 3);put(0x10004b5c,3)
    put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    before=bytes(uc.mem_read(state,124));private=bytes(uc.mem_read(record,12))
    seeds={UC_ARM_REG_R4:0x100059c4,UC_ARM_REG_R5:55,UC_ARM_REG_R6:66,
           UC_ARM_REG_R7:77,UC_ARM_REG_LR:0x100010e1}
    for r,v in seeds.items():uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,int(fault=='mask'))
    dest=[];writes=[]
    def instruction(m,a,n,u):
        if a in (0x10001040,0x10001060):dest.append(a);m.emu_stop()
    def write(m,access,a,n,v,u):
        if sp-256<=a and a+n<=sp:return
        if a==state+120:
            assert fault=='failed' and event not in (2,3) and n==4 and v==1
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            return  # existing queue validator reasserts sticky failure
        assert (state+96<=a and a+n<=state+108) or (record<=a and a+n<=record+12)
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        writes.append(a)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(0x1402d101,0,count=1000)
    accepted=fault is None and event not in (2,3)
    assert dest==[0x10001040 if accepted else 0x10001060]
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
    assert all(uc.reg_read(r)==v for r,v in seeds.items())
    expected=before[:96]+bytes(12)+before[108:] if accepted else before
    assert bytes(uc.mem_read(state,124))==expected
    assert bytes(uc.mem_read(record,12))==(bytes(12) if accepted else private)
    if not accepted:assert not writes
    assert bytes(uc.mem_read(0x10004b58,4))==struct.pack('<I',0xdeadbeef)
    assert bytes(uc.mem_read(0x10004b68,4))==struct.pack('<I',1)
