"""One fixed aligned service SRAM word per request; no pointer traversal."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_flash_metadata_direct_bridge import build_bridge


@pytest.fixture(scope='module')
def bridge(tmp_path_factory):
    return build_bridge(tmp_path_factory.mktemp('service-word'),TT_SERVICE_WORD_EXPERIMENT='1')


@pytest.mark.parametrize('index,length,phase,direction',[(0,12,1,0xc0),(127,12,1,0xc0),
    (128,12,1,0xc0),(600,12,1,0xc0),(601,12,1,0xc0),(65535,12,1,0xc0),
    (0,11,1,0xc0),(0,13,1,0xc0),(0,12,2,0xc0),(0,12,1,0x40)])
def test_fixed_words_only(bridge,index,length,phase,direction):
    entry,payload=bridge
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_write(0x1001731c,payload)
    address=0x10004368+index*4 if index<128 else 0x10006940+(index-128)*4
    admitted=index<601 and length==12 and phase==1 and direction==0xc0
    if index<601:
        # Pointer-looking data must be returned as bytes, never dereferenced.
        uc.mem_write(address,struct.pack('<I',0xdeadbeef))
    out,actual,sp,stop=0x10002001,0x10002100,0x10006000,0x10001000
    uc.mem_write(out-1,b'\xa5'*14)
    uc.mem_write(actual,b'\xef\xbe')
    uc.mem_write(sp,struct.pack('<I',phase))
    reads=[]
    def memory(machine,access,a,size,value,user):
        if access==UC_MEM_READ:
            if not (0x1001731c<=a and a+size<=0x10018000 or sp-256<=a and a+size<=sp+4):
                reads.append((a,size))
        else:
            assert (out<=a and a+size<=out+12 or actual<=a and a+size<=actual+2 or sp-256<=a and a+size<=sp)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory)
    for reg,value in ((UC_ARM_REG_R0,0x2d6900|direction),(UC_ARM_REG_R1,length<<16|index),
                      (UC_ARM_REG_R2,out),(UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(reg,value)
    uc.emu_start(entry|1,stop,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==int(admitted)
    assert reads==([(address,4)] if admitted else [])
    assert bytes(uc.mem_read(actual,2))==(b'\x0c\0' if admitted else b'\xef\xbe')
    assert bytes(uc.mem_read(out,12))==(b'SWV1'+struct.pack('<II',index,0xdeadbeef) if admitted else b'\xa5'*12)
    assert bytes(uc.mem_read(out-1,1))==bytes(uc.mem_read(out+12,1))==b'\xa5'
