"""One ARM reserve/flush/drain lifetime; register acknowledgements modeled."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_metadata_takeover_arm import takeover_code

@pytest.mark.parametrize('fault',[None,'mailbox_idle','mailbox_other','serial','queued','epoch','sticky'])
def test_arm_reserve_flush_drain(takeover_code,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402f000,0x1000),(0x40006000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x1402f300,takeover_code)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    state,events,sp,stop=0x2000d48c,0x2000384c,0x10004e20,0x10001020
    put(0x10007744,3);put(0x10004b5c,3);put(0x10000008,100);put(0x200023e8,9)
    put(0x10004b68,1);put(0x10004b58,1)
    put(events+96,1,9,1,1,0,0,0)
    pending=[];writes=[]
    def write(m,access,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        if a>=0x40006000:
            writes.append((a,v))
            assert a in (0x400061b4,0x400061bc)
            if a==0x400061bc:
                assert v==0x10001
                pending.append(get(a) if fault=='sticky' else get(a)&~v)
        else:assert state<=a and a+n<=state+64 or a==0x2000d4d0
    def instruction(m,a,n,user):
        if pending:put(0x400061bc,pending.pop())
    uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_CODE,instruction)
    def call(action):
        for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,action),(UC_ARM_REG_R2,1),
                    (UC_ARM_REG_R3,2 if fault=='serial' else 1),
                    (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
            uc.reg_write(r,v)
        uc.emu_start(0x1402f301,stop,count=4000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
        return uc.reg_read(UC_ARM_REG_R0)
    assert call(1)==1 and not writes
    assert call(0)==1 and writes==[(0x400061b4,1),(0x400061b4,0x10000)]
    put(0x400061b4,0);assert call(0)==2
    put(0x400061bc,0x90009)
    if fault=='mailbox_idle':put(0x10004b68,0)
    if fault=='mailbox_other':put(0x10004b58,3)
    if fault=='queued':put(events+116,1)
    if fault=='epoch':put(0x200023e8,10)
    before=bytes(uc.mem_read(events,124));mail=(get(0x10004b68),get(0x10004b58))
    result=call(2)
    assert bytes(uc.mem_read(events,124))==before
    assert (get(0x10004b68),get(0x10004b58))==mail
    if fault in (None,'sticky'):
        assert result==(2 if fault is None else 1)
        assert writes[-1]==(0x400061bc,0x10001) and get(0x2000d4d0)==0x10001
        assert get(0x400061bc)==(0x80008 if fault is None else 0x90009)
        assert get(state)==2 # reservation remains held, even when drain ready
    else:
        assert result==(0xffffffff if fault.startswith('mailbox') else 0)
        assert len(writes)==2 and get(0x400061bc)==0x90009
