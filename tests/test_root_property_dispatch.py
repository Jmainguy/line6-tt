"""Execute stock lookup/read/write wrappers over captured descriptors, not live IO."""
import hashlib
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes, ROOT
from amplifi_loader_elements import parse_primary_elements
from decode_live_service_table import from_transcript

CAPTURE=ROOT/'evidence/derived/firmware/phase6/ahw-dtx-service-relocated-20260831'


@pytest.mark.parametrize('key,wire,tag', [
    (0x25d,1,3),(0x399,2,1),(0x25f,3,2),(0x260,4,3),
    (0x39a,5,1),(0x39b,6,1),(0x261,7,1),(0x262,8,3),
    (0xffff,0,0)])
@pytest.mark.parametrize('operation', ['read','write'])
@pytest.mark.parametrize('result', [0,-9])
def test_root_property_dispatch(key,wire,tag,operation,result):
    raw=stock_bytes()
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    snapshot=(CAPTURE/'service-first.bin').read_bytes()
    assert hashlib.sha256(snapshot).hexdigest()=='7f8fb2d30f7204c2da64d159de40ced38284506629a30add801fa8877c3cf40c'
    before=from_transcript((CAPTURE/'table-before.txt').read_text())
    assert before==from_transcript((CAPTURE/'table-after.txt').read_text())
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for base,size in [(0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)]:
        uc.mem_map(base,size)
    for e in parse_primary_elements(image):uc.mem_write(e.destination,image[e.data_offset:e.data_end])
    uc.mem_write(0x100162c4,before)
    uc.mem_write(0x10004368,snapshot[:512])
    uc.mem_write(0x10006940,snapshot[512:])
    value,sp,stop=0x10007500,0x10007800,0x10001000
    original=bytes.fromhex('a5a5a5a5efbeadde')
    uc.mem_write(value,original)
    calls=[]
    leaf=0x10083158 if operation=='read' else 0x100830d4
    def hook(u,address,size,data):
        if address in (0x100151a2,0x100151b2):
            calls.append(('lock' if address==0x100151a2 else 'unlock',u.reg_read(UC_ARM_REG_R0)))
            u.reg_write(UC_ARM_REG_R0,0)
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
        elif address==leaf:
            args=tuple(u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2))
            calls.append(('proxy',args))
            assert args==(0x10004368,wire,value)
            if operation=='read':
                assert bytes(u.mem_read(value,4))==bytes([tag,0xa5,0xa5,0xa5])
                if result==0:u.mem_write(value+4,struct.pack('<I',0x12345678))
            else:
                assert bytes(u.mem_read(value,8))==original
            u.reg_write(UC_ARM_REG_R0,result&0xffffffff)
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    for reg,val in [(UC_ARM_REG_R0,0),(UC_ARM_REG_R1,key),(UC_ARM_REG_R2,value),
                    (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)]:uc.reg_write(reg,val)
    entry=0x10087fc0 if operation=='read' else 0x10087f48
    uc.emu_start(entry|1,stop,count=2000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==((result if wire else -21)&0xffffffff)
    assert calls[0][0]=='lock' and calls[-1]==('unlock',calls[0][1])
    assert len(calls)==(3 if wire else 2)
    expected=original
    if wire and operation=='read':
        expected=bytes([tag])+original[1:4]+(struct.pack('<I',0x12345678) if result==0 else original[4:])
    assert bytes(uc.mem_read(value,8))==expected
