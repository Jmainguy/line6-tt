"""Stock reset rewrites DMA storage outside submission-wrapper admission.

Actual reset instructions; memset and controller progress modeled. Does not
prove hardware flush completion, IRQ delivery, or that reset is safe to invoke.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from test_reader_reset_lease_hook import hook


@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('progress',['complete','prime_busy','flush_busy'])
def test_stock_reset_does_not_revoke_custom_reservation(mask,progress):
    execute_reset(mask,progress)


@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('progress',['complete','prime_busy','flush_busy'])
def test_intercept_revokes_before_real_stock_reset(hook,mask,progress):
    execute_reset(mask,progress,hook)


def execute_reset(mask,progress,hook=None):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x10080000,0x1000),
        (0x20000000,0x4000),(0x2000c000,0x2000),(0x40006000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x10011914,stock_bytes()(0x10011914,0x160))
    if hook:
        for a,b in hook.items():uc.mem_write(a,b)
    ctx,table,sp,stop=0x100059c4,0x10006000,0x10007000,0x10001020
    if hook:stop=0x100125ba
    qh,dtd,lease,writers=0x2000c800,0x2000d000,0x2000d48c,0x2000d4cc
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    put(ctx+0x148,dtd,qh,table);put(table+0xa0,64,1)
    put(lease,4,9);put(writers,0)
    uc.mem_write(qh,b'\xa5'*0x300);uc.mem_write(dtd,b'\x5a'*0x180)
    uc.mem_write(ctx+0x130,b'\x33'*24)
    put(0x400061b0,0x10000 if progress=='prime_busy' else 0)
    put(0x400061ac,1);put(0x400061bc,0x10001)
    private_before=bytes(uc.mem_read(lease,68))
    expected_private=struct.pack('<I',3)+private_before[4:] if hook else private_before
    memsets=[];mmio=[];reads=[];callbacks=[]
    def instruction(m,a,n,user):
        if hook and a in (0x10001040,0x10001060):
            assert bytes(m.mem_read(lease,68))==expected_private
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            callbacks.append(a)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        if hook and a==0x10011914:
            assert callbacks==[0x10001040,0x10001060]
            assert bytes(m.mem_read(lease,68))==expected_private
        if a==0x10080c58:
            assert bytes(m.mem_read(lease,68))==expected_private
            destination,value,length=[m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
            assert value==0
            assert (destination,length) in ((qh,0x300),(dtd,0x180),(ctx+0x130,24))
            memsets.append((destination,length))
            m.mem_write(destination,bytes(length))
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def read(m,access,a,n,v,user):
        if a in (0x400061b0,0x400061b4):reads.append(a)
        if a==0x400061b4 and progress=='complete':put(a,0)
    def write(m,access,a,n,v,user):
        if hook and a==lease:
            assert n==4 and v==3 and m.reg_read(UC_ARM_REG_PRIMASK)==1
            return
        assert not lease<=a<writers+4
        if 0x40006000<=a<0x40007000:
            assert bytes(m.mem_read(lease,68))==expected_private
            mmio.append((a,v))
    uc.hook_add(UC_HOOK_CODE,instruction)
    uc.hook_add(UC_HOOK_MEM_READ,read)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),
        (UC_ARM_REG_IPSR,24),(UC_ARM_REG_PRIMASK,mask)):uc.reg_write(r,v)
    uc.emu_start(0x100125b7 if hook else 0x10011915,stop,count=2000)
    assert bytes(uc.mem_read(lease,68))==expected_private
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    if progress!='complete':
        assert uc.reg_read(UC_ARM_REG_PC)!=stop and not memsets
        assert bytes(uc.mem_read(dtd,0x180))==b'\x5a'*0x180
        assert reads.count(0x400061b0 if progress=='prime_busy' else 0x400061b4)>100
        return
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert memsets==[(qh,0x300),(dtd,0x180),(ctx+0x130,24)]
    assert bytes(uc.mem_read(dtd,0x180))==bytes(0x180)
    assert bytes(uc.mem_read(ctx+0x130,24))==bytes(24)
    for index in range(12):assert get(qh+index*64+8)==dtd+index*32
    assert (0x400061b4,0xffffffff) in mmio
    assert (0x40006158,qh) in mmio
    assert get(lease)==(3 if hook else 4) and get(writers)==0
