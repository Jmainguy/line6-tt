"""Stock 10013090 sets stall; it neither flushes nor retires a descriptor.

Real wrapper and low-level instructions, modeled register storage, no TT I/O.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('endpoint',[0,1,3,0x80,0x81,0x83])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('busy',[0,0x10001])
def test_stall_does_not_retire(endpoint,mask,busy):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x2000c000,0x2000),(0x40006000,0x1000)):
        uc.mem_map(a,n)
    for a,n in ((0x10013090,0x2a),(0x10011e94,0x24)):
        uc.mem_write(a,raw(a,n))
    assert raw(0x10011eb4,4)==struct.pack('<I',0x400061c0)
    ctx,sp,stop=0x100059c4,0x10004e20,0x10001020
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    ctrl=0x400061c0+4*(endpoint&15)
    selected=1<<((endpoint&15)+(16 if endpoint&0x80 else 0))
    stall=0x10000 if endpoint&0x80 else 1
    put(ctrl,0x00800080);put(ctx+0xac,0x40004000)
    for a in (0x400061b0,0x400061b4,0x400061b8,0x400061bc):put(a,busy)
    descriptor=bytes([0xa5])*32
    uc.mem_write(0x2000d020,descriptor)
    reads,writes=[],[]
    def access(m,kind,a,n,value,user):
        if a>=0x40006000:
            (reads if user=='read' else writes).append((a,n,value))
        elif user=='write':
            assert sp-16<=a and a+n<=sp or a==ctx+0xac
    uc.hook_add(UC_HOOK_MEM_READ,access,'read')
    uc.hook_add(UC_HOOK_MEM_WRITE,access,'write')
    for reg,value in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,endpoint),
                      (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,mask)):
        uc.reg_write(reg,value)
    uc.emu_start(0x10013091,stop,count=100)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert [(a,n) for a,n,_ in reads]==[(ctrl,4)]
    assert writes==[(ctrl,4,0x00800080|stall)]
    assert bytes(uc.mem_read(ctx+0xac,4))==struct.pack('<I',0x40004000|selected)
    assert bytes(uc.mem_read(0x2000d020,32))==descriptor
    for a in (0x400061b0,0x400061b4,0x400061b8,0x400061bc):
        assert bytes(uc.mem_read(a,4))==struct.pack('<I',busy)
