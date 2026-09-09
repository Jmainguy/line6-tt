"""IRQ reset continuation -> registered reset -> class dispatcher -> audio.

Pinned actual instructions, no callback/helper spies; stops before IRQ loop.
Does not model device DMA or prove the complete registered callback inventory.
"""
import struct
import hashlib
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes


@pytest.mark.parametrize('slot',[None,0,7,'live'])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('skew',[0,4])
def test_registered_reset_audio_path(slot,mask,skew):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000);uc.mem_map(0x20000000,0x4000)
    uc.mem_map(0x2000c000,0x2000)
    raw=stock_bytes()
    for a,n in ((0x100125ba,16),(0x10012656,0x6e),(0x1000c218,0x154),(0x1000bb68,20),
        (0x1000c4de,10),(0x1000c538,4),(0x10013146,36)):
        uc.mem_write(a,raw(a,n))
    ctx,table,obj,sp=0x100059c4,0x10006000,0x10006400,0x10007000-skew
    if slot == 'live':
        # Three bounded observations establish this pairing for USB1/102,
        # not lifetime stability or authority to write through the object.
        folder=Path(__file__).resolve().parents[1]/'evidence/derived/firmware/phase6/callback-boot102-20260831'
        observations=[(folder/f'callbacks-{label}.bin').read_bytes() for label in ('before','during','after')]
        assert observations[0]==observations[1]==observations[2]
        assert hashlib.sha256(observations[0]).hexdigest()=='5a7250935bcc74d3e8bc6cd179f070219e90ce19687146f14f41a28bfa65240a'
        words=struct.unpack('<17I',observations[0])
        assert words[0]==1 and words[1]==0x1000c219
        assert words[2:9]==(0,)*7 and words[10:]==(0,)*7
        obj=words[9]
        assert obj==0x10005614
        slot=0
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(table+4,0x100126a1);put(table+0xb0,ctx)
    uc.mem_write(ctx+0x26,b'\xa5'*4);put(ctx+0xac,0x1122,0x3344,0x5566)
    uc.mem_write(obj,b'\xa5'*0x60);put(obj,ctx)
    uc.mem_write(ctx+0x10c,bytes([0 if slot is None else slot]))
    if slot is not None:
        # Run the actual initializer's literal load and registrar, not a
        # fixture-written callback/object table. Existing preceding slots are
        # empty, as in the separate dispatcher-boundary test.
        uc.reg_write(UC_ARM_REG_R4,obj);uc.reg_write(UC_ARM_REG_SP,sp)
        uc.emu_start(0x1000c4df,0x1000c4e8,count=100)
        assert uc.reg_read(UC_ARM_REG_PC)==0x1000c4e8
        assert uc.reg_read(UC_ARM_REG_R0)==1
        assert bytes(uc.mem_read(ctx+0xcc+slot*4,4))==struct.pack('<I',0x1000c219)
        assert bytes(uc.mem_read(ctx+0xec+slot*4,4))==struct.pack('<I',obj)
        assert bytes(uc.mem_read(ctx+0x10c,1))==bytes([slot+1])
    queues=struct.unpack('<II',raw(0x1000c35c,8))
    assert queues==(0x20000f38,0x20000810)
    queue_before=bytes(range(40))
    for a in queues:uc.mem_write(a,queue_before)
    protected=[(0x200020a4,0x1f5c),(0x2000d000,0x180),(0x2000d480,0x50)]
    for a,n in protected:uc.mem_write(a,b'\x5a'*n)
    calls=[];writes=[]
    def instruction(m,a,n,user):
        if a==0x1000c218:
            assert [m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]==[ctx,14,obj]
            calls.append(('class',a))
        if a==0x1000bb68:calls.append(('queue',m.reg_read(UC_ARM_REG_R0)))
    allowed=[(ctx+0x26,4),(ctx+0xac,12)]
    if slot is not None:allowed +=[(obj+0x3a,1),(obj+0x40,2),(obj+0x5c,4),(obj+0x30,8)]+[(a,40) for a in queues]
    def write(m,access,a,n,v,user):
        if sp-128<=a and a+n<=sp:return
        assert any(b<=a and a+n<=b+size for b,size in allowed),(hex(a),n)
        writes.append((a,n))
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R5,table);uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_PRIMASK,mask);uc.reg_write(UC_ARM_REG_IPSR,24)
    uc.emu_start(0x100125bb,0x1001236e,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1001236e
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_R5)==table
    assert bytes(uc.mem_read(ctx+0x26,4))==b'\0\0\1\0'
    assert bytes(uc.mem_read(ctx+0xac,12))==struct.pack('<III',0,0,0x10001)
    assert calls==([] if slot is None else [('class',0x1000c218),('queue',queues[0]),('queue',queues[1])])
    for a in queues:
        expected=bytearray(queue_before)
        if slot is not None:
            for offset in (0,4,8,12,24,28,32,36):expected[offset:offset+4]=bytes(4)
        assert bytes(uc.mem_read(a,40))==expected
    if slot is not None:
        assert bytes(uc.mem_read(obj+0x30,8))==struct.pack('<II',0x2000d800,0x2000d400)
        assert bytes(uc.mem_read(obj+0x3a,1))==b'\0'
        assert bytes(uc.mem_read(obj+0x40,2))==bytes(2)
        assert bytes(uc.mem_read(obj+0x5c,4))==bytes(4)
    for a,n in protected:assert bytes(uc.mem_read(a,n))==b'\x5a'*n


def test_class_registrar_known_entry_inventory():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
    from scan_thumb_calls import scan
    from scan_image_pointer_range import scan as pointer_scan
    image=(Path(__file__).resolve().parents[1]/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    result=scan(image,{0x10013146},include_tail=True,include_secondary=True)
    assert result['candidates']==[{'address':0x1000c4e4,'target':0x10013146}]
    assert not result['scope']['indirect']
    assert pointer_scan(image,0x10013146,0x1001316a)==[]
