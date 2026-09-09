"""Real entry/return hooks + takeover adapter in one emulated memory lifetime.
Stock wrapper body is deliberately omitted; this tests the admission race only.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_metadata_stock_owner_gate import gate
from test_metadata_takeover_arm import takeover_code
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('entry,ret',[(0x10011f58,0x10011fa8),(0x10011fd8,0x1001201e)])
@pytest.mark.parametrize('endpoint',[0,0x80])
def test_admitted_writer_blocks_takeover(gate,takeover_code,entry,ret,endpoint):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402f000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(entry,stock_bytes()(entry,6))
    for a,data in gate.items():uc.mem_write(a,data)
    uc.mem_write(0x1402f300,takeover_code)
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    def run(a,end):
        uc.emu_start(a|1,end,count=3000)
        assert uc.reg_read(UC_ARM_REG_PC)==end
    put(0x10007744,3);put(0x10004b5c,3);put(0x200023e8,9);put(0x10000008,100)
    for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,endpoint),
                (UC_ARM_REG_SP,0x10004e20),(UC_ARM_REG_LR,0x10001021)):
        uc.reg_write(r,v)
    run(entry,entry+6)
    assert get(0x2000d4cc)==1
    saved_sp=uc.reg_read(UC_ARM_REG_SP)
    def begin():
        for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,1),(UC_ARM_REG_R2,1),
                    (UC_ARM_REG_SP,0x10004000),(UC_ARM_REG_LR,0x10001041)):
            uc.reg_write(r,v)
        run(0x1402f300,0x10001040)
        return uc.reg_read(UC_ARM_REG_R0)
    assert begin()==0xffffffff
    assert get(0x2000d48c)==0 and get(0x2000d4cc)==1
    uc.reg_write(UC_ARM_REG_SP,saved_sp)
    uc.reg_write(UC_ARM_REG_R4,endpoint);uc.reg_write(UC_ARM_REG_R7,20)
    run(ret,0x10001020)
    assert get(0x2000d4cc)==0 and uc.reg_read(UC_ARM_REG_R0)==20
    assert begin()==1 and get(0x2000d48c)==1
    # Subsequent stock entry is rejected by that same live reservation.
    for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,endpoint),
                (UC_ARM_REG_SP,0x10004e20),(UC_ARM_REG_LR,0x10001021)):
        uc.reg_write(r,v)
    run(entry,0x10001020)
    assert uc.reg_read(UC_ARM_REG_R0)==0 and get(0x2000d4cc)==0
