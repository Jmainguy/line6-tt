"""Actual audio PRIME writer with modeled asynchronous hardware clearing.

The experimental four-byte patch exists only in emulator memory. This proves
the value written, not physical controller timing or a historical TT lockup.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R4, UC_ARM_REG_PC
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('direction',[0,1])
@pytest.mark.parametrize('readback',[0,1,0x10000,0x80000,0x3f003f])
@pytest.mark.parametrize('patched',[False,True])
def test_audio_write_echoes_other_prime_bits(direction,readback,patched):
    raw=stock_bytes()
    assert raw(0x1000c474,10)==bytes.fromhex('4ff4002363610823a361')
    assert raw(0x1000be64,4)==bytes.fromhex('41ea0202')
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000);uc.mem_map(0x40006000,0x1000)
    uc.mem_write(0x1000be12,raw(0x1000be12,0x5a))
    if patched:uc.mem_write(0x1000be64,bytes.fromhex('00bf00bf'))
    obj,ctx,table=0x10006400,0x100059c4,0x10006000
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    put(obj,ctx);put(obj+0x14,0x80000);put(obj+0x18,8)
    put(ctx+0x150,table);put(table+0xb4,0x40006000)
    put(0x400061b0,readback)
    writes=[];cleared=[]
    def instruction(m,a,size,user):
        if a==0x1000be64:
            # The register read has completed into r1. Hardware clears bits
            # before software's final store; IRQ masking cannot stop this.
            put(0x400061b0,0);cleared.append(a)
    def write(m,access,a,size,value,user):
        assert a==0x400061b0 and size==4
        writes.append(value)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R4,obj)
    uc.emu_start((0x1000be54 if direction else 0x1000be12)|1,0x1000be6c,count=30)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1000be6c and len(cleared)==1
    selected=0x80000 if direction else 8
    assert writes==[selected if patched else readback|selected]
    assert bool(writes[0]&0x10000)==(not patched and bool(readback&0x10000))
