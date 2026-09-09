"""Execute the stock normalized setter, not a live or modeled DSP write."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes, ROOT
from amplifi_loader_elements import parse_primary_elements
from catalog_audio_properties import analyze


@pytest.mark.parametrize('name', ['MainOutL','MainOutR','Ampout','Headphone',
    'GuitEnable','GuitInputGain','GuitOutputGain','Master'])
@pytest.mark.parametrize('value',[-1.0,0.0,0.25,0.5,0.5001,0.75,1.0,2.0])
@pytest.mark.parametrize('reply',[0,-9])
def test_root_normalized_setter(name,value,reply):
    stock_bytes()  # Verify pinned input before loading executable regions.
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    catalog=(ROOT/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()
    model=next(m for m in analyze(catalog)['models'] if m['name']=='ToneMatchDesktopMain')
    prop=next(p for p in model['properties'] if p['name']==name)
    words=prop['raw_words']
    key,tag,wire,lower,upper=words[2:7]
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
        uc.mem_map(a,n)
    for e in parse_primary_elements(image):uc.mem_write(e.destination,image[e.data_offset:e.data_end])
    desc,scalar,sp,stop=0x10007500,0x10007540,0x10007800,0x10001000
    # Exact catalog -> runtime projection performed by stock 0x10087984.
    uc.mem_write(desc,struct.pack('<5I',key,tag,wire,lower,upper))
    uc.mem_write(scalar,struct.pack('<f',value))
    calls=[]
    def hook(u,a,n,d):
        if a!=0x100830d4:return
        obj,ident,typed=[u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
        actual_tag=u.mem_read(typed,1)[0]
        bits=struct.unpack('<I',u.mem_read(typed+4,4))[0]
        calls.append((obj,ident,actual_tag,bits))
        u.reg_write(UC_ARM_REG_R0,reply&0xffffffff)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    for r,v in ((UC_ARM_REG_R0,0x10004368),(UC_ARM_REG_R1,desc),
        (UC_ARM_REG_R2,scalar),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(r,v)
    uc.emu_start(0x100879e9,stop,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    clamped=min(1.0,max(0.0,value))
    normalized=struct.unpack('<f',uc.mem_read(scalar,4))[0]
    if tag==2:
        assert calls==[]
        assert uc.reg_read(UC_ARM_REG_R0)==(-45&0xffffffff)
        assert normalized==pytest.approx(clamped)
    else:
        assert tag in (1,3)
        expected=int(clamped>0.5) if tag==1 else struct.unpack('<I',struct.pack('<f',clamped))[0]
        assert calls==[(0x10004368,wire,tag,expected)]
        assert normalized==pytest.approx(float(clamped>0.5) if tag==1 else clamped)
        assert uc.reg_read(UC_ARM_REG_R0)==(reply&0xffffffff)
