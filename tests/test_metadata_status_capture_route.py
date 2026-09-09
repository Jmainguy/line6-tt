"""Real patched branch/veneer/capture/stock continuation; attribution is a spy."""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
sys.path.insert(0,str(ROOT/'tools'))
from test_reader_stock_mask import stock_bytes
from test_metadata_in_attribution_arm import attribution_legacy
from scan_thumb_calls import branch_target

@pytest.fixture(scope='module')
def code(tmp_path_factory):
    d=tmp_path_factory.mktemp('status-route')
    builds=[]
    for name in ('one','two'):
        objects=[]
        for source in ('metadata_status_capture_arm_probe.c','metadata_status_capture_route.S'):
            obj=d/(name+source+'.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
                '-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
            objects.append(str(obj))
        elf=d/(name+'.elf')
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-status-capture-probe.ld'),
                        *objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        chunks={}
        for address,section in ((0x10012100,'.status_patch'),(0x10017ff0,'.status_veneer'),
                                (0x1402f000,'.text'),(0x1402f100,'.status_route')):
            binary=d/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section',section+'='+str(binary),str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        builds.append(chunks)
    assert builds[0]==builds[1]
    patch=builds[0][0x10012100]
    assert len(patch)==4 and stock_bytes()(0x10012100,4)==bytes.fromhex('43f04003')
    assert branch_target(0x10012100,*struct.unpack('<HH',patch),include_tail=True)==0x10017ff0
    assert builds[0][0x10017ff0]==bytes.fromhex('dff800f0')+struct.pack('<I',0x1402f101)
    print('capture route sections:',{hex(a):len(b) for a,b in builds[0].items()})
    return builds[0]

@pytest.mark.parametrize('skew',[0,4])
@pytest.mark.parametrize('permission',[0,1,2])
@pytest.mark.parametrize('fault',[None,'owner','occupied','unmasked'])
@pytest.mark.parametrize('token',[0x8000,0x18008])
def test_patched_capture_preserves_stock_continuation(code,skew,permission,fault,token):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402f000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x10012100,stock_bytes()(0x10012100,6))
    for a,b in code.items():uc.mem_write(a,b)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n):return struct.unpack('<'+'I'*n,uc.mem_read(a,n*4))
    put(0x20003cac,0,0,0,1,9,2,1,0)
    record=0x2000d480
    if fault=='occupied':put(record,7,8,0x1234)
    before=get(record,3)
    put(0x2000d024,token)
    regs=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,
          UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,
          UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_LR]
    values=[0x11110000+i for i in range(len(regs))]
    values[1]=0x2000d000;values[3]=token
    for r,v in zip(regs,values):uc.reg_write(r,v)
    sp=0x10007000-skew;mask=int(fault!='unmasked')
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.reg_write(UC_ARM_REG_IPSR,16);uc.reg_write(UC_ARM_REG_APSR,0x90000000)
    low=[sp];proofs=[];captures=[]
    def hook(m,a,n,u):
        low[0]=min(low[0],m.reg_read(UC_ARM_REG_SP))
        if a==0x10001060:
            proofs.append(a)
            assert m.reg_read(UC_ARM_REG_R0)==token
            assert m.reg_read(UC_ARM_REG_SP)%8==0
            put(m.reg_read(UC_ARM_REG_R1),2 if fault=='owner' else 1)
            put(m.reg_read(UC_ARM_REG_R2),9)
            for r in (UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12):
                m.reg_write(r,0xdeadbeef)
            m.reg_write(UC_ARM_REG_APSR,0xf8000000)
            m.reg_write(UC_ARM_REG_R0,permission)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==0x1402f000:
            captures.append(a)
            assert m.reg_read(UC_ARM_REG_SP)%8==0
    uc.hook_add(UC_HOOK_CODE,hook)
    uc.emu_start(0x10012101,0x10012106,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10012106
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_APSR)&0xf8000000==0x90000000
    values[3]=token|0x40
    assert [uc.reg_read(r) for r in regs]==values
    assert get(0x2000d024,1)==(token|0x40,)
    assert len(proofs)==1 and len(captures)==int(permission==1)
    assert get(record,3)==((1,9,token) if permission==1 and fault is None else before)
    assert sp-low[0]==(68+skew if permission==1 else 48+skew)


@pytest.mark.parametrize('token',[0,0x8000,0x18008,0xffffffff])
@pytest.mark.parametrize('bits',[0x10000,0x10001])
def test_capture_survives_full_stock_completion_block(code,token,bits):
    """Join the real capture route to OUT/IN dispatch and W1C ordering.

    Attribution and device callbacks remain spies, not hardware proof.
    """
    run_full_capture(code,token,bits)


@pytest.mark.parametrize('token',[0,0x8000,0x18008,0xffffffff])
@pytest.mark.parametrize('bits',[0x10000,0x10001])
def test_real_provider_through_stock_capture(code,attribution_legacy,token,bits):
    run_full_capture(code,token,bits,attribution_legacy)


def run_full_capture(code,token,bits,provider=None):
    from unicorn import UC_HOOK_MEM_WRITE
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),
                (0x2000d000,0x1000),(0x1402d000,0x3000),(0x40006000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x100120b8,raw(0x100120b8,0x76))
    uc.mem_write(0x10012300,raw(0x10012300,8))
    for a,b in code.items():uc.mem_write(a,b)
    if provider:
        binary,sub=provider[:2]
        assert sub in (0x20003cac,0x20003eac,0x20003ee8)
        provider_address=provider[2] if len(provider)>2 else 0x1402e400
        uc.mem_write(provider_address,binary)
        # Replace the former spy entry with a real branch veneer. This is
        # isolated execution wiring, not an allocated firmware patch.
        if len(provider)==2:
            uc.mem_write(0x10001060,bytes.fromhex('dff800f0')+struct.pack('<I',provider_address|1))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n=1):return struct.unpack('<'+'I'*n,uc.mem_read(a,4*n))
    controller,table=struct.unpack('<II',raw(0x10012300,8))
    ctx=0x100059c4
    put(table+0xb0,ctx)
    for offset in (0x40,0x44):put(table+offset,0x10001081)
    for offset in (0x70,0x74):put(table+offset,0)
    put(ctx+0x148,0x2000d000)
    put(0x2000d024,token)
    put(controller+0x1bc,bits)
    put(provider[1] if provider else 0x20003cac,0,0,0,1,9,2,1,0)
    if provider:
        put(0x2000d48c,4,9)
        put(0x10017fd0,1,9,100,10,2,1)
        put(0x20003ff8,9,0)
        put(ctx+0x14c,0x2000c800)
    uc.reg_write(UC_ARM_REG_SP,0x10007000)
    uc.reg_write(UC_ARM_REG_PRIMASK,1)
    uc.reg_write(UC_ARM_REG_IPSR,16)
    timeline=[]
    def instruction(m,a,n,u):
        if a==(provider_address if provider and len(provider)>2 else 0x10001060):
            assert m.reg_read(UC_ARM_REG_R0)==token
            if not provider:
                put(m.reg_read(UC_ARM_REG_R1),1)
                put(m.reg_read(UC_ARM_REG_R2),9)
                m.reg_write(UC_ARM_REG_R0,1)
                m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
            timeline.append(('attribute',token))
        elif a==0x10001080:
            event=m.reg_read(UC_ARM_REG_R1)
            assert m.reg_read(UC_ARM_REG_R0)==ctx
            assert get(0x2000d480,3)==((1,9,token) if event==3 else (0,0,0))
            timeline.append(('callback',event,get(0x2000d024)[0]))
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,u):
        if a==controller+0x1bc:timeline.append(('ack',v))
        elif a==0x2000d024:timeline.append(('token',v))
    uc.hook_add(UC_HOOK_CODE,instruction)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(0x100120b9,0x1001212e,count=1000)
    expected=[('callback',2,token),('ack',1)] if bits&1 else []
    expected += [('attribute',token),('token',token|0x40),
                 ('token',token|0xc0),('callback',3,token|0xc0),('ack',0x10000)]
    assert timeline==expected
    assert get(0x2000d480,3)==(1,9,token)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1001212e
    assert uc.reg_read(UC_ARM_REG_SP)==0x10007000
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==1
