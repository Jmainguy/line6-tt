"""Actual stock NAK dispatch, distinct from the CBR1 class callback table.

Callback bodies and controller progress are modeled, not producer exclusion.
No device access. Stops before re-entering the IRQ pending-status loop.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('endpoint',range(6))
@pytest.mark.parametrize('direction',[0,1])
@pytest.mark.parametrize('mode',['present','absent','masked'])
def test_nak_callback_table(endpoint,direction,mode):
    raw=stock_bytes()
    assert struct.unpack('<I',raw(0x100125a0,4))[0]==0x10008c60
    assert struct.unpack('<I',raw(0x100125a4,4))[0]==0x40006000
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000);uc.mem_map(0x40006000,0x1000)
    uc.mem_map(0x2000d000,0x1000)
    uc.mem_write(0x100123a8,raw(0x100123a8,0x200))
    table,ctx,sp,stub=0x10008c60,0x100059c4,0x10007000,0x10001000
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    slot=endpoint*2+direction
    bit=1<<(endpoint+16*direction)
    put(table+0xb0,ctx)
    for i in range(12):
        put(table+0x40+i*4,stub|1 if mode!='absent' else 0)
        put(table+0x70+i*4,0xdead0000+i)
    put(0x40006178,bit)
    put(0x4000617c,0 if mode=='masked' else bit)
    # A custom lease is not consulted by this dispatch fragment itself.
    uc.mem_write(0x2000d48c,b'\xa5'*68)
    writes=[];calls=[]
    def instruction(m,a,n,user):
        if a==stub:
            calls.append(tuple(m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)))
            m.reg_write(UC_ARM_REG_R0,0xcccccccc)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,user):
        assert (a==sp and n==4) or (a==0x40006178 and n==4)
        if a==0x40006178:writes.append(v)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_SP,sp)
    uc.emu_start(0x100123a9,0x10012032,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10012032 and uc.reg_read(UC_ARM_REG_SP)==sp
    assert calls==([(ctx,4+direction,0xdead0000+slot)] if mode=='present' else [])
    assert writes==([] if mode=='masked' else [bit])
    assert bytes(uc.mem_read(0x2000d48c,68))==b'\xa5'*68


@pytest.mark.parametrize('direction',[0,1])
@pytest.mark.parametrize('busy',[0,1,0xdeadbeef])
@pytest.mark.parametrize('mask',[0,1])
def test_actual_ep0_registration_dispatch_and_callback(direction,busy,mask):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x10080000,0x5000),
                (0x40006000,0x1000),(0x2000d000,0x1000)):uc.mem_map(a,n)
    for a,n in ((0x10013032,0x18),(0x10013070,4),(0x10013078,18),
                (0x1001311c,42),(0x100123a8,0x200),(0x100126c4,44)):
        uc.mem_write(a,raw(a,n))
    table,ctx,sp=0x10008c60,0x100059c4,0x10007000
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    put(ctx+0x150,table);put(table+0xb0,ctx)
    # Successful task-creation boundary: stock initializer has r4=0/r5=ctx.
    uc.reg_write(UC_ARM_REG_R4,0);uc.reg_write(UC_ARM_REG_R5,ctx)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.emu_start(0x10013033,0x1001304a,count=200)
    assert get(table+0x40)==get(table+0x44)==0x100126c5
    assert get(table+0x70)==get(table+0x74)==0
    flag,selector,signal=[struct.unpack('<I',raw(a,4))[0] for a in (0x100126e4,0x100126e8,0x100126ec)]
    put(flag,busy);put(selector,0xa5a5a5a5)
    put(0x40006178,1<<(16*direction));put(0x4000617c,0x10001)
    uc.mem_write(0x2000d48c,b'\xa5'*68)
    signals=[];mmio=[]
    def instruction(m,a,n,user):
        if a==0x1008446e:
            assert get(flag)==1 and get(selector)==4+direction
            signals.append(m.reg_read(UC_ARM_REG_R0))
            m.reg_write(UC_ARM_REG_R0,0)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,user):
        assert sp-64<=a and a+n<=sp+4 or (a in (flag,selector,0x40006178) and n==4)
        if a==0x40006178:mmio.append(v)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(0x100123a9,0x10012032,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10012032
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert signals==([signal] if not busy else [])
    assert get(flag)==(1 if not busy else busy)
    assert get(selector)==(4+direction if not busy else 0xa5a5a5a5)
    assert mmio==[1<<(16*direction)]
    assert bytes(uc.mem_read(0x2000d48c,68))==b'\xa5'*68


def test_nak_registrar_direct_inventory():
    from scan_thumb_calls import scan
    from scan_image_pointer_range import scan as pointers
    image=(Path(__file__).resolve().parents[1]/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    result=scan(image,{0x1001311c},include_tail=True,include_secondary=True)
    assert [x['address'] for x in result['candidates']]==[
        0x1000c4f0,0x1000c4fc,0x1001303a,0x10013046,0x100132d0,0x10013306]
    assert not result['scope']['indirect']
    assert pointers(image,0x1001311c,0x10013146)==[]
