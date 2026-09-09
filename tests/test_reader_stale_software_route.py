"""Stale software notifications only; no DMA retirement or live installation."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def stale(tmp_path_factory):
    folder=tmp_path_factory.mktemp('stale-software');results=[]
    for label in ('one','two'):
        objects=[]
        for source,flags in (
            ('reader_task_tail_route.S',['-DTT_TAIL_NAME=tt_reader_task_stale',
                '-DTT_TAIL_SECTION=.task_stale_route','-DTT_TAIL_GUARD=tt_stale_software_guard']),
            ('reader_event_retire.c',['-DTT_RETIRE_STALE_SOFTWARE','-DTT_BOUND_COMPLETIONS',
                '-DTT_RETIRE_NAME=tt_stale_software_guard','-DTT_RETIRE_SECTION=".stale_software_guard"'])):
            obj=folder/(label+source+'.o');objects.append(str(obj))
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
                '-ffreestanding','-fno-builtin','-I',str(ROOT/'firmware'),*flags,
                '-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
        elf=folder/(label+'.elf')
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-stale-software-route.ld'),
                        *objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','-u',str(elf)])
        chunks={}
        for section,address in (('route',0x1402d100),('guard',0x1402d200)):
            binary=folder/(label+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={binary}',str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        results.append(chunks)
    assert results[0]==results[1]
    return results[0]


@pytest.mark.parametrize('event',range(1,8))
@pytest.mark.parametrize('fault',[None,'current','future','epoch_zero','epoch_saturated','serial','wrong_task','masked'])
def test_stale_software_retirement(stale,event,fault,layout=None):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000),(0x14020000,0x10000)):
        uc.mem_map(a,n)
    for a,b in stale.items():uc.mem_write(a,b)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    state,epoch_address,entry,loop,fault_stop=layout or (0x20003000,0x20003100,0x1402d100,0x10001040,0x10001060)
    record,sp=0x10004e5c,0x10004e1c
    epoch=10 if fault=='current' else 11 if fault=='future' else 9
    put(state,8,10,3);put(state+96,7,epoch,event,8,0,1,0)
    put(record,6 if fault=='serial' else 7,epoch,event)
    put(epoch_address,0 if fault=='epoch_zero' else 0xffffffff if fault=='epoch_saturated' else 10)
    put(0x10007744,4 if fault=='wrong_task' else 3);put(0x10004b5c,3)
    put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    before=bytes(uc.mem_read(state,124));private=bytes(uc.mem_read(record,12))
    accepted=fault is None and event>=4
    def write(m,access,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        assert accepted and m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert state+96<=a and a+n<=state+108 or record<=a and a+n<=record+12
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R4,0x100059c4);uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_PRIMASK,int(fault=='masked'))
    stop=loop if accepted else fault_stop
    uc.emu_start(entry|1,stop,count=2000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='masked')
    assert bytes(uc.mem_read(state,124))==(before[:96]+bytes(12)+before[108:] if accepted else before)
    assert bytes(uc.mem_read(record,12))==(bytes(12) if accepted else private)
    assert bytes(uc.mem_read(0x10004b58,4))==struct.pack('<I',0xdeadbeef)
    assert bytes(uc.mem_read(0x10004b68,4))==struct.pack('<I',1)
