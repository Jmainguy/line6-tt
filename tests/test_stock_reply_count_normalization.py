"""Actual stock count normalization with modeled receive leaves; no device IO."""
import struct
import sys
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes, ROOT


@pytest.fixture(scope='module')
def guard(tmp_path_factory):
    folder=tmp_path_factory.mktemp('reply-count-guard')
    obj,elf=folder/'guard.o',folder/'guard.elf'
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-c',
        str(ROOT/'tests/reply_count_guard_probe.S'),'-o',str(obj)],check=True)
    subprocess.run(['ld.lld','-T',str(ROOT/'tests/reply_count_guard_probe.ld'),str(obj),'-o',str(elf)],check=True)
    chunks=[]
    for section in ('patch','guard'):
        out=folder/f'{section}.bin'
        subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={out}',str(elf)],check=True)
        chunks.append(out.read_bytes())
    return (*chunks,0x10089a00)


@pytest.mark.parametrize('wire_count,normalized,reads',[
    (1,4,1),(0x40000001,4,1),(0x40000000,0,0),
    (0,0,0),(0xfffffff7,0xfffffff7,0)])
@pytest.mark.parametrize('guarded', [False,True])
@pytest.mark.parametrize('request_id',[42,0x80000001,0xffffffff])
def test_raw_count_information_lost(wire_count,normalized,reads,guarded,request_id,guard):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10080000,0xa000);uc.mem_map(0x10000000,0x20000)
    uc.mem_write(0x10082666,raw(0x10082666,0x7a))
    if guarded:
        assert raw(0x10082698,4)==bytes.fromhex('92006260')
        uc.mem_write(0x10082698,guard[0]);uc.mem_write(guard[2],guard[1])
    obj,stream,record,payload,sp,stop=0x10002000,0x10002100,0x10002200,0x10002300,0x10007800,0x10001000
    uc.mem_write(obj+4,struct.pack('<I',stream))
    uc.mem_write(record,struct.pack('<4I',0,0,payload,512))
    payload_reads=[]
    def hook(u,address,size,data):
        if address==0x100825c6: result=obj
        elif address==0x10082492: result=1
        elif address==0x10082466:
            assert u.reg_read(UC_ARM_REG_R2)==8
            u.mem_write(u.reg_read(UC_ARM_REG_R1),struct.pack('<II',request_id,wire_count))
            result=8
        elif address==0x10082470:
            assert u.reg_read(UC_ARM_REG_R1)==payload
            count=u.reg_read(UC_ARM_REG_R2);payload_reads.append(count)
            assert count==4
            u.mem_write(payload,struct.pack('<I',0x12345678));result=4
        else:return
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    for r,v in [(UC_ARM_REG_R0,0),(UC_ARM_REG_R1,record),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)]:uc.reg_write(r,v)
    uc.emu_start(0x10082667,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==1
    expected=0xffffffd7 if guarded and request_id==0x80000001 and wire_count<0x80000000 and wire_count!=1 else normalized
    assert struct.unpack('<4I',uc.mem_read(record,16))==(request_id,expected,payload,512)
    assert len(payload_reads)==reads
