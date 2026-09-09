"""Stock task events4/5 through actual class dispatch to receive boundary.

Vendor handler and receive leaves are modeled. No actual DMA, task scheduling
or no-reprime proof is claimed. The callback pairing is pinned live evidence.
"""
import hashlib
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from test_metadata_stock_owner_gate import gate
from test_reader_task_tail_route import tail


@pytest.mark.parametrize('event',[4,5])
@pytest.mark.parametrize('request_type',[0,0x20,0x40,0x60,0x80,0xa0,0xc0,0xe0])
@pytest.mark.parametrize('vendor_result',[0,1,2])
def test_nak_task_receive_admission(event,request_type,vendor_result):
    execute_nak_task(event,request_type,vendor_result)


def execute_nak_task(event,request_type,vendor_result,gate_chunks=None,reservation=0,mask=0,real_vendor=False,tail_chunks=None,tail_fault=False):
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    if gate_chunks:
        uc.mem_map(0x20000000,0x4000);uc.mem_map(0x2000d000,0x1000)
        uc.mem_map(0x1402f000,0x1000)
        uc.mem_write(0x10011f58,raw(0x10011f58,6))
        for address,data in gate_chunks.items():uc.mem_write(address,data)
        uc.mem_write(0x2000d48c,struct.pack('<I',reservation)+b'\xa5'*60)
        uc.mem_write(0x2000d4cc,struct.pack('<I',7))
        uc.mem_write(0x20003cac,b'\xa5'*32)
    for a,n in ((0x10012818,24),(0x10012e1c,84),(0x10012656,0x4a),
                (0x1000c218,0x144),(0x10013146,36)):
        uc.mem_write(a,raw(a,n))
    ctx,table,sp,stop,vendor=0x100059c4,0x10008c60,0x10007000,0x10012f64,0x10001000
    if real_vendor:
        vendor=0x10012f70
        uc.mem_write(vendor,raw(vendor,0x90))
        uc.mem_write(0x10013108,raw(0x10013108,0x14))
    live=(Path(__file__).resolve().parents[1]/'evidence/derived/firmware/phase6/callback-boot102-20260831/callbacks-before.bin').read_bytes()
    assert hashlib.sha256(live).hexdigest()=='5a7250935bcc74d3e8bc6cd179f070219e90ce19687146f14f41a28bfa65240a'
    words=struct.unpack('<17I',live);assert words[0:2]==(1,0x1000c219)
    obj=words[9]
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    put(obj,ctx);put(ctx+0x150,table);put(table+0x34,vendor|1)
    put(ctx+0x118,0x10005c00);uc.mem_write(ctx+0x11c,struct.pack('<H',37))
    uc.mem_write(ctx+0x128,bytes([request_type]))
    uc.mem_write(ctx+0x12e,struct.pack('<H',53))
    if real_vendor:
        # Actual vendor registrar selects its fixed stock wrapper. The
        # request1 handler pointer is not called by phase4.
        for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,0xdeadbeef),
                    (UC_ARM_REG_LR,0x10001021)):uc.reg_write(r,v)
        uc.emu_start(0x10013109,0x10001020,count=100)
        assert struct.unpack('<I',uc.mem_read(table+0x34,4))[0]==vendor|1
    # Execute the real registrar with the live-observed pairing.
    for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,words[1]),(UC_ARM_REG_R2,obj),
                (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,0x10001021)):uc.reg_write(r,v)
    uc.emu_start(0x10013147,0x10001020,count=100)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10001020
    if tail_chunks:
        assert gate_chunks and reservation and event==4 and mask==0
        uc.mem_map(0x1402d000,0x1000)
        for a,data in tail_chunks.items():uc.mem_write(a,data)
        # Future cancellation completion stays queued while event4 is active.
        uc.mem_write(0x20003000,struct.pack('<3I',8,9,3))
        uc.mem_write(0x20003060,struct.pack('<7I',7,9,4,8,0,1,0))
        uc.mem_write(0x10004e5c,struct.pack('<3I',6 if tail_fault else 7,9,4))
        put(0x10007744,3);put(0x10004b5c,3)
        put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
        events_before=bytes(uc.mem_read(0x20003000,124))
        record_before=bytes(uc.mem_read(0x10004e5c,12))
    tail_running=False
    calls=[]
    def instruction(m,a,n,user):
        if tail_running and a in (0x10001040,0x10001060):m.emu_stop()
        if gate_chunks and a==0x10011f5e:
            assert reservation==0,'reserved EP0 reached stock descriptor mutation'
            m.emu_stop()
        if a==0x1000c218:
            assert [m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]==[ctx,4,obj]
            calls.append(('class',))
        if a in (vendor,0x10011f58):
            args=tuple(m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3))
            calls.append(('vendor',args[:2]) if a==vendor else ('receive',args))
            if real_vendor and a==vendor:return
            if gate_chunks and a==0x10011f58:return
            m.reg_write(UC_ARM_REG_R0,vendor_result if a==vendor else 0)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,user):
        if tail_running and (0x20003060<=a and a+n<=0x2000306c or 0x10004e5c<=a and a+n<=0x10004e68):
            assert not tail_fault and m.reg_read(UC_ARM_REG_PRIMASK)==1
            return
        if real_vendor and a in (ctx+0x118,ctx+0x11c):
            assert event==4 and request_type==0x40
            assert (n,v)==((4,ctx+0x2a) if a==ctx+0x118 else (2,53))
            return
        if gate_chunks and a==0x2000d4cc:
            assert reservation==0 and n==4 and v==8
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            return
        assert sp-256<=a and a+n<=sp+28,(hex(a),n)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R4,ctx);uc.reg_write(UC_ARM_REG_R3,event-1)
    uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.emu_start(0x10012819,stop,count=1000)
    admitted=bool(gate_chunks) and reservation==0
    assert uc.reg_read(UC_ARM_REG_PC)==(0x10011f5e if admitted else stop)
    assert uc.reg_read(UC_ARM_REG_SP)==sp-((48 if real_vendor else 24) if admitted else 0)
    expected=[]
    if event==4:
        expected.append(('class',))
        vendor_called=request_type&0x60==0x40
        if vendor_called:expected.append(('vendor',(ctx,4)))
        if real_vendor and vendor_called:
            expected.append(('receive',(ctx,0,0x10005c00 if request_type&0x80 else ctx+0x2a,
                                        0 if request_type&0x80 else 53)))
        elif not vendor_called or vendor_result==0:
            expected.append(('receive',(ctx,0,0x10005c00,0 if request_type&0x80 else 37)))
    assert calls==expected
    if tail_chunks:
        # Explicit experimental-tail boundary, not an installed stock patch.
        # Resume the same state after actual receive denial/vendor return.
        assert bytes(uc.mem_read(0x20003000,124))==events_before
        tail_running=True
        uc.emu_start(0x1402d101,0,count=2000)
        assert uc.reg_read(UC_ARM_REG_PC)==(0x10001060 if tail_fault else 0x10001040)
        assert uc.reg_read(UC_ARM_REG_SP)==sp
        expected_events=events_before if tail_fault else events_before[:96]+bytes(12)+events_before[108:]
        assert bytes(uc.mem_read(0x20003000,124))==expected_events
        assert bytes(uc.mem_read(0x10004e5c,12))==(record_before if tail_fault else bytes(12))
        assert struct.unpack('<I',uc.mem_read(0x10004b58,4))[0]==0xdeadbeef
        assert struct.unpack('<I',uc.mem_read(0x10004b68,4))[0]==1
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    if gate_chunks:
        assert bytes(uc.mem_read(0x2000d48c,64))==struct.pack('<I',reservation)+b'\xa5'*60
        assert bytes(uc.mem_read(0x2000d4cc,4))==struct.pack('<I',8 if admitted else 7)
        assert bytes(uc.mem_read(0x20003cac,32))==b'\xa5'*32


@pytest.mark.parametrize('request_type',[0,0x80])
@pytest.mark.parametrize('reservation',[1,2,3,4,0xffffffff])
@pytest.mark.parametrize('mask',[0,1])
def test_deferred_nak_receive_is_vetoed_by_actual_gate(gate,request_type,reservation,mask):
    execute_nak_task(4,request_type,0,gate,reservation,mask)


@pytest.mark.parametrize('request_type',[0,0x80])
@pytest.mark.parametrize('mask',[0,1])
def test_unreserved_deferred_receive_reaches_stock_body(gate,request_type,mask):
    execute_nak_task(4,request_type,0,gate,0,mask)


@pytest.mark.parametrize('request_type',[0x40,0xc0])
@pytest.mark.parametrize('reservation',[0,1,2,3,4,0xffffffff])
@pytest.mark.parametrize('mask',[0,1])
def test_actual_vendor_nak_path_and_gate(gate,request_type,reservation,mask):
    execute_nak_task(4,request_type,1,gate,reservation,mask,real_vendor=True)


@pytest.mark.parametrize('request_type',[0x40,0xc0])
@pytest.mark.parametrize('event',[4,5])
def test_actual_vendor_nak_callback_without_gate(event,request_type):
    execute_nak_task(event,request_type,1,real_vendor=True)


@pytest.mark.parametrize('request_type',[0,0x80,0x40,0xc0])
@pytest.mark.parametrize('tail_fault',[False,True])
def test_rejected_nak_tail_preserves_queued_cancellation(gate,tail,request_type,tail_fault):
    execute_nak_task(4,request_type,1,gate,4,0,real_vendor=bool(request_type&0x40),
                     tail_chunks=tail,tail_fault=tail_fault)
