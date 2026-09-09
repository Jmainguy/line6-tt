"""Stock tuner sequence/typed constructors; property IO and notifications modeled."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes, ROOT
from amplifi_loader_elements import parse_primary_elements


@pytest.mark.parametrize('argument',[0,1,2,256,0xffffffff])
@pytest.mark.parametrize('first',[0,7,-9])
@pytest.mark.parametrize('second',[0,7,-11])
def test_tuner_sequence(argument,first,second):
    stock_bytes()
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
        uc.mem_map(a,n)
    for e in parse_primary_elements(image):uc.mem_write(e.destination,image[e.data_offset:e.data_end])
    calls=[];notices=[];order=[]
    def hook(u,a,n,d):
        if a==0x10087f48:
            service,key,typed=[u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
            bits=struct.unpack('<I',u.mem_read(typed+4,4))[0]
            calls.append((service,key,u.mem_read(typed,1)[0],bits))
            order.append('write')
            u.reg_write(UC_ARM_REG_R0,(first if len(calls)==1 else second)&0xffffffff)
        elif a==0x10087da4:
            notices.append(tuple(u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)))
            order.append('notify')
            u.reg_write(UC_ARM_REG_R0,0xdeadbeef)
        else:return
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    sp,stop=0x10007800,0x10001000
    for r,v in ((UC_ARM_REG_R0,argument),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(r,v)
    uc.emu_start(0x1008832d,stop,count=5000)
    expected=[(0,0x25f,2,0),(2,0x251,1,int(bool(argument&255)))] if argument else [
        (2,0x251,1,0),(0,0x25f,2,1)]
    if first<0:expected=expected[:1]
    assert calls==expected
    tuner_called=any(c[0]==2 for c in calls)
    assert len(notices)==int(tuner_called)
    if tuner_called:
        # Boolean serialization uses low byte; notification converts the
        # original unsigned 32-bit argument to float, even on write failure.
        assert notices[0][1:]==(0x251,struct.unpack('<I',struct.pack('<f',argument))[0])
    assert order==(['write'] if argument and first<0 else
        ['write','write','notify'] if argument else
        ['write','notify']+([] if first<0 else ['write']))
    result=first if first<0 else min(second,0)
    assert uc.reg_read(UC_ARM_REG_R0)==(result&0xffffffff)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
