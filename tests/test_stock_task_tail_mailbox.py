"""Raw stock callback/tail sequence; signal/wait are explicit spies.

Reproduces the early-busy-release counterexample using stock instructions,
not the Python mailbox model. Does not assert this interleaving occurs stock.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

@pytest.mark.parametrize('incoming',[1,2,3,4])
@pytest.mark.parametrize('mask',[0,1])
def test_old_tail_releases_new_mailbox(incoming,mask):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x10080000,0x10000)
    for a,n in ((0x100126c4,0x2c),(0x10012f64,12),(0x1001280c,0x12),
                (0x10012a98,8)):
        uc.mem_write(a,raw(a,n))
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    sp,stop=0x10004e1c,0x10001020
    uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    signals=[];waits=[]
    def hook(m,a,n,u):
        if a==0x1008446e:
            assert m.reg_read(UC_ARM_REG_R0)==0x10004b60
            signals.append(get(0x10004b58))
            m.reg_write(UC_ARM_REG_R0,0)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==0x1008446a:
            waits.append((get(0x10004b68),get(0x10004b58)))
            m.emu_stop()  # no modeled scheduler or actual semaphore consumption
    uc.hook_add(UC_HOOK_CODE,hook)
    def callback(event):
        uc.reg_write(UC_ARM_REG_R1,event)
        uc.reg_write(UC_ARM_REG_LR,stop|1)
        uc.emu_start(0x100126c5,stop,count=100)
        assert uc.reg_read(UC_ARM_REG_PC)==stop
        assert uc.reg_read(UC_ARM_REG_SP)==sp
        return uc.reg_read(UC_ARM_REG_R0)
    # Counterfactual integration: old cancellation has released busy early.
    put(0x10004b58,3);put(0x10004b68,0)
    assert callback(incoming)==1
    assert get(0x10004b68)==1 and signals==[incoming]
    # Resuming the old dispatch at the original tail clears the NEW busy flag.
    uc.emu_start(0x10012f65,0,count=100)
    assert waits==[(0,incoming)]
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert callback(7)==1
    assert signals==[incoming,7]
    assert get(0x10004b58)==7 and get(0x10004b68)==1
