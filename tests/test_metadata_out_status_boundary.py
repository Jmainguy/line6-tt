"""Stock phase-4 fallback versus candidate lease. Demonstrates missing status path.
The class dispatcher is the only spy; its zero result selects stock fallback.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_metadata_stock_owner_gate import gate
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('lease',[0,4])
@pytest.mark.parametrize('count',[0,20])
def test_phase4_out_status_cannot_use_stock_under_custom_lease(gate,lease,count):
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402f000,0x1000)):uc.mem_map(a,n)
    for a,n in ((0x10012e1c,0x54),(0x10011f58,0x18)):uc.mem_write(a,raw(a,n))
    for a,b in gate.items():uc.mem_write(a,b)
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    ctx,sp,tail,builder=0x100059c4,0x10004e20,0x10012f64,0x10011a74
    put(ctx+0x128,0x002a69c0);put(ctx+0x150,0x10006200)
    put(ctx+0x118,0x10005a00)
    uc.mem_write(ctx+0x11c,struct.pack('<H',count))
    put(0x2000d48c,lease)
    reached=[];args=[];calls=[]
    def instruction(m,a,n,user):
        if a==0x10012656:
            assert m.reg_read(UC_ARM_REG_R0)==ctx and m.reg_read(UC_ARM_REG_R1)==4
            calls.append(a);m.reg_write(UC_ARM_REG_R0,0)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        if a==builder:
            args.append(tuple(m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)))
            reached.append(a);m.emu_stop()
        if a==tail:reached.append(a);m.emu_stop()
    def write(m,access,a,n,v,user):
        assert sp-64<=a and a+n<=sp+0x18 or a==0x2000d4cc
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R4,ctx);uc.reg_write(UC_ARM_REG_SP,sp)
    uc.emu_start(0x10012e1d,0,count=300)
    assert calls==[0x10012656]
    assert reached==[tail if lease else builder]
    assert args==([] if lease else [(ctx,0,0x10005a00,0)])
    if lease:assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_R0)==0
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
