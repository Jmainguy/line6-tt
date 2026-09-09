"""Stock unlink does not exempt parentless/root objects from destruction."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('object_address',[0x10004368,0x10004388])
def test_parentless_object_still_reaches_recursive_cleanup_and_pool_free(object_address):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x10080000,0xa000)
    uc.mem_write(0x10081f1a,stock_bytes()(0x10081f1a,74))
    words=struct.pack('<8I',0x10003f60,0x314000,0,0xffffffff,0,0,0,0)
    uc.mem_write(object_address,words)
    sp,stop=0x10006000,0x10001000
    events=[]
    def code(machine,address,size,user):
        if address in (0x10081dac,0x10081db0,0x10081eec,0x10081ec4):
            events.append((address,machine.reg_read(UC_ARM_REG_R0)))
            machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        assert sp-8<=address and address+size<=sp
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R0,object_address)
    uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(0x10081f1b,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert events==[(0x10081dac,0x10003f60),(0x10081db0,0x10003f60),
                    (0x10081eec,object_address),(0x10081ec4,object_address)]
    assert bytes(uc.mem_read(object_address,32))==words
