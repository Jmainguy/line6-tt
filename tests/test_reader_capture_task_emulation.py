"""Execute actual adapter bytes; callees are stubs, NOT hardware/RTOS proof."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
    UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_LR,UC_ARM_REG_SP,
    UC_ARM_REG_CONTROL,UC_ARM_REG_IPSR,UC_ARM_REG_PRIMASK,UC_ARM_REG_BASEPRI,
    UC_ARM_REG_FAULTMASK)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module')
def adapter():
    return (combined('--with-flush-capture-task')/'flush-capture-task.bin').read_bytes()


def execute(code,*,quiet=1,ipsr=0,control=0,primask=0,basepri=0,faultmask=0,
            current=3,usb=3,result=2,wake=1):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x10000)
    uc.mem_map(0x20000000,0x11000)
    uc.mem_write(0x2000d9a4,code)
    capture,signal,stop=0x2000d954,0x200037a8,0x2000fff0
    for addr in (capture,signal,stop): uc.mem_write(addr,bytes.fromhex('7047'))
    for addr,value in ((0x10007744,current),(0x10004b5c,usb),
                       (0x200023e8,8),(0x10000008,9)):
        uc.mem_write(addr,struct.pack('<I',value))
    # Sentinel owner/event bytes: the adapter may set only the failure fields.
    uc.mem_write(0x2000384c,bytes([0xa5])*120+bytes(4))
    uc.mem_write(0x20003cac,bytes([0x5a])*28+bytes(4))
    saved={UC_ARM_REG_R4:0x44444444,UC_ARM_REG_R5:0x55555555,
           UC_ARM_REG_R6:0x66666666}
    for reg,value in {**saved,UC_ARM_REG_SP:0x20010ff0,UC_ARM_REG_LR:stop|1,
                     UC_ARM_REG_R0:quiet,UC_ARM_REG_CONTROL:control,
                     UC_ARM_REG_IPSR:ipsr,UC_ARM_REG_PRIMASK:primask,
                     UC_ARM_REG_BASEPRI:basepri,UC_ARM_REG_FAULTMASK:faultmask}.items():
        uc.reg_write(reg,value)
    calls=[]
    reached=[]
    def memory_write(machine,access,address,size,value,user):
        if 0x20010fe0<=address and address+size<=0x20010ff0:
            return  # exact 16-byte compiler frame
        assert address in (0x200038c4,0x20003cc8) and size==4 and value==1
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        assert calls==['capture','wake'] and not wake and result!=1
    def hook(machine,address,size,user):
        if address==capture:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            assert tuple(machine.reg_read(r) for r in
                         (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2))==(8,9,1)
            calls.append('capture'); machine.reg_write(UC_ARM_REG_R0,result)
        elif address==signal:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==0
            assert machine.reg_read(UC_ARM_REG_R0)==0
            calls.append('wake'); machine.reg_write(UC_ARM_REG_R0,wake)
        elif address==stop:
            reached.append(True); machine.emu_stop()
    uc.hook_add(UC_HOOK_CODE,hook)
    uc.hook_add(UC_HOOK_MEM_WRITE,memory_write)
    uc.emu_start(0x2000d9a5,0,count=300)
    assert reached,'adapter exceeded bounded instruction budget or did not return'
    assert uc.reg_read(UC_ARM_REG_SP)==0x20010ff0
    for reg,value in saved.items(): assert uc.reg_read(reg)==value
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==primask
    assert bytes(uc.mem_read(0x2000384c,120))==bytes([0xa5])*120
    assert bytes(uc.mem_read(0x20003cac,28))==bytes([0x5a])*28
    failures=tuple(struct.unpack('<I',uc.mem_read(addr,4))[0]
                   for addr in (0x200038c4,0x20003cc8))
    return uc.reg_read(UC_ARM_REG_R0),calls,failures


@pytest.mark.parametrize('override',[
    {'quiet':0},{'quiet':2},{'ipsr':16},{'control':1},
    {'primask':1},{'basepri':128},{'faultmask':1},
    {'current':16},{'current':0xffffffff},{'usb':4}])
def test_rejected_callers_make_no_calls(adapter,override):
    assert execute(adapter,**override)==(0,[],(0,0))


@pytest.mark.parametrize('result',[0,1,2])
@pytest.mark.parametrize('wake',[0,1])
def test_capture_result_and_wake_failures(adapter,result,wake):
    got,calls,failures=execute(adapter,result=result,wake=wake)
    expected_calls=['capture']+([] if result==1 else ['wake'])
    failed=result!=1 and wake==0
    assert calls==expected_calls
    assert got==(0 if failed else result)
    assert failures==((1,1) if failed else (0,0))
