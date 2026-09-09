"""Real linked reset revocation callbacks, stopped before stock reset body."""
import struct
import hashlib
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE,UC_HOOK_MEM_READ
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module')
def candidate():
    return combined('--with-live-diagnostics-reset-lease')


def verify_callbacks(folder):
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(folder/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    chunks={0x100125b6:(folder/'usb_reset_patch.bin').read_bytes(),
        0x1001731c:(folder/'ahb-code.bin').read_bytes(),
        0x1402ee60:(folder/'reset-intercept.bin').read_bytes(),
        0x20002600:(folder/'ahb-experimental-code.bin').read_bytes()}
    cases=0
    for phase in (0,4):
        for epoch in (0,9,0xfffffffe,0xffffffff):
            for mask in (0,1):
                for skew in (0,4):
                    for scenario in ('pristine','inflight','send_failed','bad_count'):
                        execute_callbacks(chunks,symbols,phase,epoch,mask,skew,scenario)
                        cases+=1
    assert cases==128
    for mask in (0,1):
        for skew in (0,4):
            for scenario in ('pristine','inflight','send_failed','bad_count'):
                for progress in ('complete','prime_busy','flush_busy'):
                    execute_callbacks(chunks,symbols,4,9,mask,skew,scenario,progress)
                execute_callbacks(chunks,symbols,4,9,mask,skew,scenario,'complete',registered=True)


def execute_callbacks(chunks,s,phase,epoch,mask,skew,scenario,stock_reset=None,registered=False):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),
        (0x2000c000,0x2000),(0x1402d000,0x3000),(0x40006000,0x1000),
        (0x10080000,0x1000)):uc.mem_map(a,n)
    for a,b in chunks.items():uc.mem_write(a,b)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n):return struct.unpack('<'+'I'*n,uc.mem_read(a,n*4))
    lease=0x2000d48c;sp=0x10007000-skew
    tracker,read,policy,count,session=[s[n] for n in (
        'tt_metadata_epoch','tt_probe_state','tt_probe_policy','tt_probe_policy_count','tt_probe_session')]
    put(lease,phase,*range(1,17));lease_before=bytes(uc.mem_read(lease,68))
    put(tracker,epoch)
    pristine=scenario=='pristine'
    read_before=(0,)*7 if pristine else (5 if scenario=='send_failed' else 2,0x80000007,0x80000007,123,10,5,0x1234)
    cookie=(0,0,0,0) if pristine else (11,22,33,44)
    put(read,*read_before);put(session,0 if pristine else 1,*cookie)
    policy_before=bytes(192) if pristine else bytes(range(192));uc.mem_write(policy,policy_before)
    prior_count=0 if pristine else 17 if scenario=='bad_count' else 16
    put(count,prior_count)
    preserved_ranges=[(s['tt_probe_submissions'],32),(s['tt_probe_events'],124),
        (s['tt_probe_bindings'],8),(s['tt_probe_flush_state'],36)]
    for a,n in preserved_ranges:uc.mem_write(a,b'\xa5'*n)
    ctx,table,qh,dtd=0x100059c4,0x10006000,0x2000c800,0x2000d000
    if stock_reset:
        from test_reader_stock_mask import stock_bytes
        uc.mem_write(0x10011914,stock_bytes()(0x10011914,0x160))
        put(ctx+0x148,dtd,qh,table);put(table+0xa0,64,1)
        uc.mem_write(qh,b'\x5a'*0x300);uc.mem_write(dtd,b'\x5a'*0x180)
        uc.mem_write(ctx+0x130,b'\x33'*24)
        put(0x400061b0,0x10000 if stock_reset=='prime_busy' else 0)
        put(0x400061ac,1);put(0x400061bc,0x10001)
    if registered:
        assert stock_reset=='complete'
        raw=stock_bytes()
        live=(Path(__file__).resolve().parents[1]/'evidence/derived/firmware/phase6/callback-boot102-20260831/callbacks-before.bin').read_bytes()
        assert hashlib.sha256(live).hexdigest()=='5a7250935bcc74d3e8bc6cd179f070219e90ce19687146f14f41a28bfa65240a'
        words=struct.unpack('<17I',live)
        assert words[0:2]==(1,0x1000c219)
        obj=words[9]
        assert obj==0x10005614
        for a,n in ((0x100125ba,16),(0x10012656,0x6e),(0x1000c218,0x154),
            (0x1000bb68,20),(0x1000c4de,10),(0x1000c538,4),(0x10013146,36)):
            uc.mem_write(a,raw(a,n))
        put(table+4,0x100126a1);put(table+0xb0,ctx)
        uc.mem_write(obj,b'\xa5'*0x60);put(obj,ctx)
        uc.reg_write(UC_ARM_REG_R4,obj);uc.reg_write(UC_ARM_REG_SP,sp)
        uc.emu_start(0x1000c4df,0x1000c4e8,count=100)
        assert get(ctx+0xcc,1)==(words[1],) and get(ctx+0xec,1)==(obj,)
        assert bytes(uc.mem_read(ctx+0x10c,1))==b'\x01'
        queues=(0x20000f38,0x20000810)
        queue_before=bytes(range(40))
        for a in queues:uc.mem_write(a,queue_before)
    allowed=[(lease,4),(tracker,4),(read,28),(session,4),(count,4),(policy,192)]
    stock_running=False
    registered_running=False
    calls=[]
    def instruction(m,a,n,user):
        if a in (s['tt_probe_setup_observe'],s['tt_probe_policy_revoke']):
            assert get(lease,1)==(3 if phase else 0,)
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            assert m.reg_read(UC_ARM_REG_SP)%8==0
            calls.append(a)
    def write(m,access,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        if stock_running:
            assert bytes(m.mem_read(lease,68))==struct.pack('<I',3 if phase else 0)+lease_before[4:]
            stock_allowed=[(qh,0x300),(dtd,0x180),(ctx+0x130,24),(table+0xa4,1),
                (0x40006140,8),(0x40006148,4),(0x40006158,4),(0x40006178,8),
                (0x400061ac,4),(0x400061b4,4),(0x400061bc,4),(0x400061c0,24)]
            if registered_running:
                stock_allowed=[(ctx+0x26,4),(ctx+0xac,12),(obj+0x3a,1),
                    (obj+0x40,2),(obj+0x5c,4),(obj+0x30,8)]+[(a,40) for a in queues]
            assert any(b<=a and a+n<=b+size for b,size in stock_allowed),(hex(a),n)
            return
        assert any(b<=a and a+n<=b+size for b,size in allowed),(hex(a),n)
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    regs={UC_ARM_REG_R0:0x100059c4,UC_ARM_REG_R1:11,UC_ARM_REG_R2:22,
        UC_ARM_REG_R3:33,UC_ARM_REG_R4:44,UC_ARM_REG_R12:1212}
    if registered:regs[UC_ARM_REG_R5]=table
    for r,v in regs.items():uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask);uc.reg_write(UC_ARM_REG_IPSR,24)
    uc.emu_start(0x100125b7,0x10011914,count=4000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10011914
    assert calls==[s['tt_probe_setup_observe'],s['tt_probe_policy_revoke']]
    assert get(tracker,1)==(min(epoch+1,0xffffffff),)
    assert get(session,5)==(0 if pristine else 2,*cookie)
    assert get(read,7)==(read_before if pristine else (
        5 if scenario=='send_failed' else 6,*read_before[1:5],0,0))
    assert get(count,1)==(0,)
    assert bytes(uc.mem_read(policy,192))==(policy_before if pristine or prior_count>16 else bytes(192))
    assert bytes(uc.mem_read(lease,68))==struct.pack('<I',3 if phase else 0)+lease_before[4:]
    for a,n in preserved_ranges:assert bytes(uc.mem_read(a,n))==b'\xa5'*n
    assert all(uc.reg_read(r)==v for r,v in regs.items())
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_LR)==0x100125bb
    if stock_reset:
        # Resume the SAME machine after the assertions above. All hardware and
        # stock context fixtures were initialized before revocation started.
        stock_running=True
        protected=[(lease,68),(tracker,4),(read,28),(session,20),(count,4),(policy,192)]+preserved_ranges
        snapshots=[bytes(uc.mem_read(a,n)) for a,n in protected]
        memsets=[];polls=[]
        def stock_instruction(m,a,n,user):
            if a==0x10080c58:
                dest,value,length=[m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
                assert value==0 and (dest,length) in ((qh,0x300),(dtd,0x180),(ctx+0x130,24))
                memsets.append((dest,length));m.mem_write(dest,bytes(length))
                m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        def controller_read(m,access,a,n,v,user):
            if a in (0x400061b0,0x400061b4):polls.append(a)
            if a==0x400061b4 and stock_reset=='complete':put(a,0)
        uc.hook_add(UC_HOOK_CODE,stock_instruction);uc.hook_add(UC_HOOK_MEM_READ,controller_read)
        uc.emu_start(0x10011915,0x100125ba,count=2000)
        assert [bytes(uc.mem_read(a,n)) for a,n in protected]==snapshots
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
        if stock_reset=='complete':
            assert uc.reg_read(UC_ARM_REG_PC)==0x100125ba and uc.reg_read(UC_ARM_REG_SP)==sp
            assert memsets==[(qh,0x300),(dtd,0x180),(ctx+0x130,24)]
            assert bytes(uc.mem_read(dtd,0x180))==bytes(0x180)
            for index in range(12):assert get(qh+index*64+8,1)==(dtd+index*32,)
            if registered:
                # Continue the same machine through the registered callback.
                # No state or register repair after reset; actual initializer
                # installed the observed pairing before reset began.
                registered_running=True
                delivery=[]
                def registered_instruction(m,a,n,user):
                    if a==0x1000c218:
                        assert [m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]==[ctx,14,obj]
                        delivery.append(a)
                    if a==0x1000bb68:delivery.append(m.reg_read(UC_ARM_REG_R0))
                uc.hook_add(UC_HOOK_CODE,registered_instruction)
                uc.emu_start(0x100125bb,0x1001236e,count=1000)
                assert uc.reg_read(UC_ARM_REG_PC)==0x1001236e
                assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
                assert delivery==[0x1000c218,*queues]
                assert [bytes(uc.mem_read(a,n)) for a,n in protected]==snapshots
                assert get(obj+0x30,2)==(0x2000d800,0x2000d400)
                for a in queues:
                    expected=bytearray(queue_before)
                    for offset in (0,4,8,12,24,28,32,36):expected[offset:offset+4]=bytes(4)
                    assert bytes(uc.mem_read(a,40))==expected
        else:
            assert uc.reg_read(UC_ARM_REG_PC)!=0x100125ba and not memsets
            assert bytes(uc.mem_read(dtd,0x180))==b'\x5a'*0x180
            assert polls.count(0x400061b0 if stock_reset=='prime_busy' else 0x400061b4)>100


def test_real_reset_callbacks(candidate):
    verify_callbacks(candidate)
