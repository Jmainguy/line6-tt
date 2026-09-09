"""Reproduce legacy orphaning and verify the opt-in guarded entry."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_SP,
                               UC_ARM_REG_LR,UC_ARM_REG_PRIMASK)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from scan_thumb_calls import branch_target


@pytest.fixture(scope='module')
def builds():
    old=combined('--with-flush-capture-task')
    new=combined('--with-bound-retire-guard')
    again=combined('--with-bound-retire-guard')
    for path in new.glob('*.bin'):
        assert path.read_bytes()==(again/path.name).read_bytes()
    for path in old.glob('*.bin'):
        a,b=path.read_bytes(),(new/path.name).read_bytes()
        if path.name=='event-retire.bin':
            assert a[:12]==b[:12] and a[16:]==b[16:]
            assert branch_target(0x200039d8,*struct.unpack('<HH',b[12:16]))==0x2000da68
        else: assert a==b,path.name
    assert len((new/'event-retire-guard.bin').read_bytes())==212
    assert 0x2000dc00-0x2000db3c==196
    return old,new


def run(directory,code,skew):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x10000); uc.mem_map(0x20000000,0x11000)
    uc.mem_write(0x200039cc,(directory/'event-retire.bin').read_bytes())
    if (directory/'event-retire-guard.bin').exists():
        uc.mem_write(0x2000da68,(directory/'event-retire-guard.bin').read_bytes())
    def put(a,*values): uc.mem_write(a,struct.pack('<'+'I'*len(values),*values))
    put(0x10007744,3); put(0x10004b5c,3)
    events,record,sub,binding=0x2000384c,0x10004e5c,0x20003cac,0x20003ccc
    put(events+96,1,7,code); put(events+108,1,0,0,0); put(record,1,7,code)
    # Deliberately retain submission/binding witnesses, even for ordinary
    # event tests: generic retirement must never touch these separate objects.
    put(sub,1,7,3,2,7,2,2,0); put(binding,1,2)
    owners=bytes(uc.mem_read(sub,40))
    before=bytes(uc.mem_read(events,124)+uc.mem_read(record,12))
    stop=0x2000fff0; reached=[]
    uc.mem_write(stop,bytes.fromhex('7047'))
    def hook(machine,address,size,user):
        if address==stop: reached.append(True); machine.emu_stop()
    uc.hook_add(UC_HOOK_CODE,hook)
    sp=0x20010ff0-skew
    for reg,value in ((UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),
                       (UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,record)):
        uc.reg_write(reg,value)
    uc.emu_start(0x200039cd,0,count=500)
    assert reached and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
    assert bytes(uc.mem_read(sub,40))==owners
    after=bytes(uc.mem_read(events,124)+uc.mem_read(record,12))
    return uc.reg_read(UC_ARM_REG_R0),before,after


@pytest.mark.parametrize('code',range(1,8))
@pytest.mark.parametrize('skew',[0,4])
def test_guarded_entry_keeps_bound_completions(builds,code,skew):
    old,new=builds
    old_result,before,after=run(old,code,skew)
    assert old_result==1 and before!=after  # reproduces legacy hazard for 2/3
    result,before,after=run(new,code,skew)
    if code in (2,3): assert result==0 and before==after
    else: assert result==1 and before!=after
