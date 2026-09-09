"""Execute stock SETUP tripwire copy with an older EP0 transfer still busy.

W1C and tripwire behavior are explicit hardware models, not live evidence.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('busy',[0,1,0x10000,0x10001])
@pytest.mark.parametrize('replacement',[False,True])
@pytest.mark.parametrize('mask',[0,1])
def test_setup_copy_is_not_transfer_retirement(busy,replacement,mask):
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x2000c000,0x2000),(0x40006000,0x1000)):
        uc.mem_map(a,n)
    for a,n in ((0x10011ee4,0x74),(0x100118e4,0x12)):
        uc.mem_write(a,raw(a,n))
    ctx,out,sp,stop=0x100059c4,0x10006000,0x10004e20,0x10001020
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    put(ctx+0x14c,0x2000c800)
    first=(0x002a69c0,20<<16);second=(0x002869c0,52<<16)
    for a,v in zip((0x2000c828,0x2000c82c),first):put(a,v)
    put(0x400061ac,1);put(0x40006140,1)
    for a in (0x400061b0,0x400061b4,0x400061b8,0x400061bc):put(a,busy)
    descriptor=bytes([0xa5])*64;uc.mem_write(0x2000d000,descriptor)
    writes=[];pending=[];replaced=[];copies=[]
    def write(m,access,a,n,v,user):
        if a>=0x40006000:
            writes.append((a,v))
            if a==0x400061ac:pending.append(get(a)&~v)
        else:
            assert sp-16<=a and a+n<=sp or out<=a and a+n<=out+8
    def instruction(m,a,n,user):
        if pending:put(0x400061ac,pending.pop())
        if a==0x10011f10:copies.append(a)
        if a==0x10011f24 and replacement and not replaced:
            # Controller invalidates tripwire after the first copy.
            put(0x40006140,get(0x40006140)&~0x2000)
            for p,v in zip((0x2000c828,0x2000c82c),second):put(p,v)
            replaced.append(True)
    uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_CODE,instruction)
    for reg,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,0),(UC_ARM_REG_R2,out),
                  (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,mask)):
        uc.reg_write(reg,v)
    uc.emu_start(0x10011ee5,stop,count=300)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_R0)==8
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert (get(out),get(out+4))==(second if replacement else first)
    assert len(copies)==(2 if replacement else 1)
    assert get(0x400061ac)==0 and not get(0x40006140)&0x2000
    assert {a for a,v in writes}=={0x400061ac,0x40006140}
    for a in (0x400061b0,0x400061b4,0x400061b8,0x400061bc):assert get(a)==busy
    assert bytes(uc.mem_read(0x2000d000,64))==descriptor
