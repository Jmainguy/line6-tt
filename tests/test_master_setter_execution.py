"""Execute stock Master setter and conversion helpers; DSP/indicator leaves modeled."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes, ROOT
from amplifi_loader_elements import parse_primary_elements


@pytest.mark.parametrize('input_value,index', [(0.,0),(.5,12),(1.,24),(-1.,0),(2.,24),(.25,6),(.01,0),(.99,23)])
@pytest.mark.parametrize('forward_result', [0, 7, -9])
def test_actual_master_conversion_and_failed_write_shadow(input_value,index,forward_result):
    raw = stock_bytes()
    assert raw(0x1008614c,4) == struct.pack('<f',24.)
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base,size in [(0x10000000,0x20000),(0x10080000,0xa000),
                      (0x20000000,0x4000),(0x14010000,0x1e000)]:
        uc.mem_map(base,size)
    for e in parse_primary_elements(image):
        uc.mem_write(e.destination,image[e.data_offset:e.data_end])
    split = struct.unpack_from('<I',image,4)[0]
    uc.mem_write(0x14010000,image[split:])
    value,sp,stop = 0x10007000,0x10007800,0x10001000
    uc.mem_write(value,struct.pack('<If',3,input_value))
    shadow = struct.unpack('<I',raw(0x1008615c,4))[0]
    indicator = struct.unpack('<I',raw(0x10086158,4))[0]
    uc.mem_write(shadow,struct.pack('<I',0x12345678))
    uc.mem_write(indicator,struct.pack('<I',0x87654321))
    calls=[]
    def hook(u,address,size,data):
        if address == 0x10087f90:
            args=[u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
            typed=bytes(u.mem_read(args[3],8))
            calls.append(('forward',args[:3],typed))
            assert struct.unpack('<I',u.mem_read(shadow,4))[0] == index
            u.reg_write(UC_ARM_REG_R0,forward_result & 0xffffffff)
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
        elif address == 0x1008598c:
            calls.append(('indicator',u.reg_read(UC_ARM_REG_R0)))
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    for reg,val in [(UC_ARM_REG_R0,0),(UC_ARM_REG_R1,0x260),
                    (UC_ARM_REG_R2,1),(UC_ARM_REG_R3,value),
                    (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)]:
        uc.reg_write(reg,val)
    uc.emu_start(0x10085fb1,stop,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert calls[0][0:2]==('forward',[0,0x260,1])
    assert calls[0][2][0]==3
    assert calls[0][2][4:8]==image[split+0x1e8+4*index:split+0x1ec+4*index]
    assert len(calls)==(1 if forward_result<0 else 2)
    assert struct.unpack('<I',uc.mem_read(shadow,4))[0]==index
    assert struct.unpack('<I',uc.mem_read(indicator,4))[0]==(0x87654321 if forward_result<0 else 0)
    assert uc.reg_read(UC_ARM_REG_R0)==(forward_result & 0xffffffff if forward_result<0 else 0)


@pytest.mark.parametrize('service', [0, 0xffffffff])
@pytest.mark.parametrize('key', [0x399,0x39a,0x39b,0x261,0x25f,0x25d])
def test_root_frontend_silently_ignores_other_properties(service,key):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10080000,0xa000)
    uc.mem_map(0x10000000,0x10000)
    uc.mem_write(0x10085fb0,raw(0x10085fb0,0x1bc))
    sp,stop=0x10007800,0x10001000
    writes=[]; addresses=[]
    uc.hook_add(UC_HOOK_MEM_WRITE,lambda u,a,p,n,v,d:writes.append((p,n)))
    uc.hook_add(UC_HOOK_CODE,lambda u,a,n,d:addresses.append(a))
    # Poison value pointer remains unmapped: this branch must not read it.
    for reg,value in [(UC_ARM_REG_R0,service),(UC_ARM_REG_R1,key),
                      (UC_ARM_REG_R2,1),(UC_ARM_REG_R3,0xdeadbeef),
                      (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)]:
        uc.reg_write(reg,value)
    uc.emu_start(0x10085fb1,stop,count=100)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==0
    assert addresses==[0x10085fb0,0x10085fb4,0x10085fb6,0x10085fb8,
        0x10085fba,0x10085fbc,0x10085fbe]+(
        [0x10085fc0,0x10085fc2] if service==0 else [])+[
        0x10085fc4,0x10085fc8,0x10085fca,0x10086008,0x1008600c,
        0x10086148,0x1008614a]
    assert writes and all(sp-32<=p and p+n<=sp for p,n in writes)
