"""Execute admitted retirement with real core and a fixture quiescence input."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
    UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PRIMASK,UC_ARM_REG_CONTROL,
    UC_ARM_REG_IPSR,UC_ARM_REG_BASEPRI,UC_ARM_REG_FAULTMASK)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module')
def build():
    baseline=combined('--with-bound-retire-guard')
    one=combined('--with-completion-retire-task')
    two=combined('--with-completion-retire-task')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes()==(one/path.name).read_bytes(),path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes()==(two/path.name).read_bytes(),path.name
    assert len((one/'completion-retire-task.bin').read_bytes())==130
    assert len((one/'completion-retire-entry.bin').read_bytes())==20
    assert (one/'completion_retire_task.su').read_text().endswith('\t8\tstatic\n')
    assert 0x2000dc00-0x2000dbd4==44
    return one


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('skew',[0,4])
@pytest.mark.parametrize('reject',[None,'quiet','context','record','task','range',
                                  'mask','privilege','handler','basepri','faultmask',
                                  'unclaimed','serial'])
def test_admitted_completion_retirement(build,d,skew,reject):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for address in (0x10000000,0x10080000): uc.mem_map(address,0x10000)
    uc.mem_map(0x20000000,0x11000)
    for address,name in ((0x2000db3c,'completion-retire-task.bin'),
                          (0x2000dbc0,'completion-retire-entry.bin'),
                          (0x10089c84,'completion-code.bin')):
        uc.mem_write(address,(build/name).read_bytes())
    def put(address,*values): uc.mem_write(address,struct.pack('<'+'I'*len(values),*values))
    sub,events,binding,record=0x20003cac,0x2000384c,0x20003ccc,0x10004e5c
    put(0x10007744,16 if reject=='range' else 3)
    put(0x10004b5c,4 if reject=='task' else 3)
    put(sub+12*d,1,7,3); put(sub+12*(1-d),2,7,3); put(sub+24,2,0)
    put(binding+4*d,1); put(binding+4*(1-d),2)
    put(record,2 if reject=='serial' else 1,7,2+d)
    put(events+96,0 if reject=='unclaimed' else 1,7,2+d)
    put(events+108,1,0,0,0)
    def snapshot(): return bytes(uc.mem_read(sub,40)+uc.mem_read(events,124)+uc.mem_read(record,12))
    before=snapshot(); stop=0x2000fff0; reached=[]; calls=[]
    uc.mem_write(stop,bytes.fromhex('7047'))
    def hook(machine,address,size,user):
        if address==0x10089dc8:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            assert machine.reg_read(UC_ARM_REG_SP)%8==0
            calls.append(True)
        elif address==stop: reached.append(True); machine.emu_stop()
    uc.hook_add(UC_HOOK_CODE,hook)
    mask=int(reject=='mask')
    for reg,value in ((UC_ARM_REG_SP,0x20010ff0-skew),(UC_ARM_REG_LR,stop|1),
        (UC_ARM_REG_R0,0 if reject=='context' else 0x100059c4),
        (UC_ARM_REG_R1,0 if reject=='record' else record),(UC_ARM_REG_R2,0 if reject=='quiet' else 1),
        (UC_ARM_REG_PRIMASK,mask),(UC_ARM_REG_CONTROL,int(reject=='privilege')),
        (UC_ARM_REG_IPSR,16 if reject=='handler' else 0),
        (UC_ARM_REG_BASEPRI,128 if reject=='basepri' else 0),
        (UC_ARM_REG_FAULTMASK,int(reject=='faultmask'))): uc.reg_write(reg,value)
    uc.emu_start(0x2000dbc1,0,count=1000)
    assert reached and uc.reg_read(UC_ARM_REG_SP)==0x20010ff0-skew
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert bool(calls)==(reject in (None,'unclaimed','serial'))
    if reject:
        assert uc.reg_read(UC_ARM_REG_R0)==0 and snapshot()==before
    else:
        assert uc.reg_read(UC_ARM_REG_R0)==1
        assert bytes(uc.mem_read(sub+12*d,12))==bytes(12)
        assert bytes(uc.mem_read(binding+4*d,4))==bytes(4)
        assert bytes(uc.mem_read(events+96,12))==bytes(12)
        assert bytes(uc.mem_read(record,12))==bytes(12)
        assert bytes(uc.mem_read(sub+12*(1-d),12))==struct.pack('<III',2,7,3)
        assert bytes(uc.mem_read(binding+4*(1-d),4))==struct.pack('<I',2)
