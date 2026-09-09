"""Real admission/body/return chain; controller progress and memset modeled.

The counter proves software call lifetime only, not DMA retirement. A takeover
injected after admission must still see the outstanding producer. No device I/O.
"""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_CODE, UC_HOOK_MEM_WRITE)
from unicorn.arm_const import *

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_metadata_stock_owner_gate import gate
from test_reader_stock_mask import stock_bytes

CTX, STACK, STOP = 0x100059c4, 0x10007000, 0x10001020
WRITERS, LEASE, PRIME = 0x2000d4cc, 0x2000d48c, 0x400061b0


@pytest.mark.parametrize('direction',[0,1])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('scenario',['complete','descriptor_busy','prime_busy','takeover_midcall'])
def test_stock_writer_count_covers_builder_and_prime(gate,direction,mask,scenario):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for base,size in ((0x10000000,0x20000),(0x10080000,0x1000),
                      (0x20000000,0x4000),(0x2000c000,0x2000),
                      (0x40006000,0x1000),(0x1402f000,0x1000)):
        uc.mem_map(base,size)
    raw=stock_bytes()
    for address,size in ((0x100118e4,0x12),(0x10011a74,0xc0),(0x10011f58,0xd0)):
        uc.mem_write(address,raw(address,size))
    for address,data in gate.items():uc.mem_write(address,data)
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    endpoint=direction*0x80
    bit=1<<(direction*16)
    dtd=0x2000d000+direction*32
    qh=0x2000c800+direction*64
    entry=0x10011fd8 if direction else 0x10011f58
    wait=0x10012014 if direction else 0x10011f9e
    put(CTX+0x148,0x2000d000);put(CTX+0x14c,0x2000c800)
    put(0x400061b8,bit if scenario=='descriptor_busy' else 0)
    uc.mem_write(dtd,b'\xa5'*32)
    uc.mem_write(qh,b'\x5a'*64)
    timeline=[]
    body_writes=[]
    visits={}
    def instruction(m,a,n,u):
        visits[a]=visits.get(a,0)+1
        if a==0x10011a74:
            assert get(WRITERS)==1
            if scenario=='takeover_midcall':
                # Reservation arrives after admission: it cannot retroactively
                # stop this call. An exclusion provider MUST veto count=1.
                put(LEASE,1)
                timeline.append(('takeover',get(WRITERS)))
        elif a==0x10080c58:
            assert get(WRITERS)==1
            assert [m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]==[dtd,0,32]
            m.mem_write(dtd,bytes(32))
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==wait and scenario!='prime_busy':
            put(PRIME,0)  # modeled hardware accepts PRIME; not retirement
        if a in (0x10011aa6,wait):assert get(WRITERS)==1
    def write(m,access,a,n,v,u):
        if a==WRITERS:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            timeline.append(('writers',v))
        elif dtd<=a<dtd+32 or qh<=a<qh+64 or a==PRIME:
            assert get(WRITERS)==1
            assert m.reg_read(UC_ARM_REG_PRIMASK)==mask
            body_writes.append((a,n,v))
    uc.hook_add(UC_HOOK_CODE,instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for reg,value in ((UC_ARM_REG_R0,CTX),(UC_ARM_REG_R1,endpoint),
                      (UC_ARM_REG_R2,0x10005a2e),(UC_ARM_REG_R3,20),
                      (UC_ARM_REG_SP,STACK),(UC_ARM_REG_LR,STOP|1),
                      (UC_ARM_REG_PRIMASK,mask)):
        uc.reg_write(reg,value)
    uc.emu_start(entry|1,STOP,count=2000)
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    if scenario in ('descriptor_busy','prime_busy'):
        assert uc.reg_read(UC_ARM_REG_PC)!=STOP
        assert get(WRITERS)==1 and timeline==[('writers',1)]
        assert visits[0x10011aa6 if scenario=='descriptor_busy' else wait]>100
        if scenario=='descriptor_busy':
            assert not body_writes
            assert bytes(uc.mem_read(dtd,32))==b'\xa5'*32
        return
    assert uc.reg_read(UC_ARM_REG_PC)==STOP
    assert uc.reg_read(UC_ARM_REG_SP)==STACK
    assert uc.reg_read(UC_ARM_REG_R0)==20
    assert get(WRITERS)==0
    assert timeline==([('writers',1),('takeover',1),('writers',0)]
                      if scenario=='takeover_midcall' else [('writers',1),('writers',0)])
    assert [v for a,n,v in body_writes if a==PRIME]==[bit]
    assert get(qh+8)==dtd and get(dtd)==1
    # Stock software completion of this wrapper does not clear Active in dTD.
    assert get(dtd+4)&0x80
    if scenario=='takeover_midcall':assert get(LEASE)==1
