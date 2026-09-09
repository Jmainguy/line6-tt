"""Fixed callback-table diagnostic, never a pointer-following reader."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_MEM_READ
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_flash_metadata_direct_bridge import build_bridge


@pytest.fixture(scope='module')
def bridge(tmp_path_factory):
    root=tmp_path_factory.mktemp('callback-words')
    one=build_bridge(root/'one',TT_CALLBACK_WORD_EXPERIMENT='1')
    two=build_bridge(root/'two',TT_CALLBACK_WORD_EXPERIMENT='1')
    assert one==two
    return one


@pytest.mark.parametrize('index',list(range(17))+[17,65535])
@pytest.mark.parametrize('length,phase,direction,request_id',[
    (12,1,0xc0,0x69),(11,1,0xc0,0x69),(13,1,0xc0,0x69),
    (12,2,0xc0,0x69),(12,1,0x40,0x69),(12,1,0xc0,0x68)])
def test_fixed_callback_table_words(bridge,index,length,phase,direction,request_id):
    entry,payload,*segments=bridge
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS);uc.mem_map(0x10000000,0x20000)
    uc.mem_write(0x1001731c,payload)
    if segments:
        uc.mem_map(0x10080000,0xa000);uc.mem_map(0x20000000,0x4000)
        for address,data in segments[0]:uc.mem_write(address,data)
    uc.mem_write(0x10005a90,struct.pack('<16I',*([0xdeadbeef]*16)))
    uc.mem_write(0x10005ad0,b'\xff\xa5\xa5\xa5')
    out,actual,sp,stop=0x10002001,0x10002100,0x10007000,0x10001000
    uc.mem_write(out-1,b'\xa5'*14);uc.mem_write(actual,b'\xef\xbe')
    uc.mem_write(sp,struct.pack('<I',phase));reads=[]
    def memory(m,access,a,n,v,user):
        if access==UC_MEM_READ:
            if not (0x1001731c<=a and a+n<=0x10018000 or sp-256<=a and a+n<=sp+4):reads.append((a,n))
        else:assert (out<=a and a+n<=out+12 or actual<=a and a+n<=actual+2 or sp-256<=a and a+n<=sp)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory)
    for r,v in ((UC_ARM_REG_R0,0x2e0000|request_id<<8|direction),(UC_ARM_REG_R1,length<<16|index),
        (UC_ARM_REG_R2,out),(UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):uc.reg_write(r,v)
    uc.emu_start(entry|1,stop,count=10000)
    admitted=index<17 and (length,phase,direction,request_id)==(12,1,0xc0,0x69)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==int(admitted)
    assert reads==([(0x10005ad0,1) if index==0 else (0x10005a90+(index-1)*4,4)] if admitted else [])
    assert bytes(uc.mem_read(out,12))==(b'CBR1'+struct.pack('<II',index,255 if index==0 else 0xdeadbeef) if admitted else b'\xa5'*12)
    assert bytes(uc.mem_read(actual,2))==(b'\x0c\0' if admitted else b'\xef\xbe')
    assert bytes(uc.mem_read(out-1,1))==bytes(uc.mem_read(out+12,1))==b'\xa5'
