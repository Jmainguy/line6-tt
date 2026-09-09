"""Bounded AHB read in the unrelocated real bridge, no device access."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_flash_metadata_direct_bridge import build_bridge


@pytest.fixture(scope='module',params=['0','1'])
def bridge(tmp_path_factory,request):
    return build_bridge(tmp_path_factory.mktemp('ahb-word'),TT_AHB_WORD_EXPERIMENT='1',
                        TT_DSP_TX_EXPERIMENT=request.param)


@pytest.mark.parametrize('index,length,phase,direction',[(0,12,1,0xc0),(136,12,1,0xc0),
    (2006,12,1,0xc0),(2007,12,1,0xc0),(65535,12,1,0xc0),
    (0,11,1,0xc0),(0,13,1,0xc0),(0,12,2,0xc0),(0,12,1,0x40)])
def test_only_one_aligned_allowed_word(bridge,index,length,phase,direction):
    entry,payload = bridge
    uc = Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x20000000,0x4000)
    uc.mem_write(0x1001731c,payload)
    source = 0x200020a4+index*4
    admitted = index<2007 and length==12 and phase==1 and direction==0xc0
    if index<2007:
        uc.mem_write(source,struct.pack('<I',0xfacef00d))
    out,actual,sp,stop = 0x10002001,0x10002100,0x10006000,0x10001000
    uc.mem_write(out-1,b'\xa5'*14)
    uc.mem_write(actual,b'\xef\xbe')
    uc.mem_write(sp,struct.pack('<I',phase))
    reads = []
    def memory(machine,access,address,size,value,user):
        if access == UC_MEM_READ:
            if not (0x1001731c <= address and address+size <= 0x10018000 or
                    sp-256 <= address and address+size <= sp+4):
                reads.append((address,size))
        else:
            assert (out <= address and address+size <= out+12 or
                    actual <= address and address+size <= actual+2 or
                    sp-256 <= address and address+size <= sp)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory)
    for reg,value in ((UC_ARM_REG_R0,0x2c6900|direction),(UC_ARM_REG_R1,length<<16|index),
                      (UC_ARM_REG_R2,out),(UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(reg,value)
    uc.emu_start(entry|1,stop,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==int(admitted)
    assert reads == ([(source,4)] if admitted else [])
    assert bytes(uc.mem_read(actual,2)) == (b'\x0c\0' if admitted else b'\xef\xbe')
    assert bytes(uc.mem_read(out,12)) == (b'AHW1'+struct.pack('<II',index,0xfacef00d) if admitted else b'\xa5'*12)
    assert bytes(uc.mem_read(out-1,1)) == bytes(uc.mem_read(out+12,1)) == b'\xa5'
