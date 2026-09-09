"""Execute pinned stock signal and all callees; no signal-function spies.

Task lists are fixture-owned, valid and stable. PendSV is observed as an MMIO
request, not serviced: this does not measure scheduler latency or live IRQs.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('waiter',[None,0,15])
@pytest.mark.parametrize('count',[0,1])
@pytest.mark.parametrize('exception',[0,16])
def test_stock_signal_execution(mask,waiter,count,exception):
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000);uc.mem_map(0xe000e000,0x1000)
    for a,n in ((0x100165ce,0x56),(0x1001640e,0x16),(0x10016828,12),(0x10009274,20)):
        uc.mem_write(a,raw(a,n))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    head=struct.unpack('<I',raw(0x10016830,4))[0]
    icsr=struct.unpack('<I',raw(0x10009284,4))[0]
    assert head==0x10000060 and icsr==0xe000ed04
    pool,sem,sp,stop=0x10007748,0x10004b60,0x10004e20,0x10001020
    put(head,pool);put(sem,count,1)
    for i in range(16):
        a=pool+44*i
        put(a+8,sem if waiter==i else 0x10000080)
        put(a+16,0x10)
        put(a+40,pool+44*(i+1) if i<15 else 0)
    writes=[]
    def write(m,access,a,n,v,user):
        if sp-16<=a and a+n<=sp:return
        allowed=[sem]
        if waiter is not None:allowed += [pool+44*waiter+8,pool+44*waiter+16,icsr]
        assert n==4 and a in allowed,(hex(a),n,v)
        if a!=icsr:assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        writes.append((a,v))
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for r,v in ((UC_ARM_REG_R0,sem),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),
                (UC_ARM_REG_PRIMASK,mask),(UC_ARM_REG_IPSR,exception)):uc.reg_write(r,v)
    assert uc.reg_read(UC_ARM_REG_IPSR)==exception
    uc.emu_start(0x100165cf,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==0 and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_IPSR)==exception
    if waiter is None:
        assert get(sem)==1 and all(a==sem for a,v in writes)
    else:
        assert get(sem)==count
        assert get(pool+44*waiter+8)==0 and get(pool+44*waiter+16)==0x12
        assert writes==[(pool+44*waiter+8,0),(pool+44*waiter+16,0x12),(icsr,0x10000000)]
