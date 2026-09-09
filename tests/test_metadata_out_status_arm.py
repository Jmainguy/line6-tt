import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def out_code(tmp_path_factory):
    folder=tmp_path_factory.mktemp('out-status-arm');outputs=[]
    for name in ('first','second'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_out_status_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-out-status-arm.ld'),str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0]==outputs[1]
    print('OUT status bytes',len(outputs[0]));return outputs[0]

@pytest.mark.parametrize('fault',[None,'proof','writer','mask','identity','status','setup','wait','complete'])
def test_out_status_arm(out_code,fault,poll_chunks=None,followup='active'):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000c000,0x2000),
                (0x1402d000,0x3000),(0x40006000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x1402fa00,out_code)
    for a,b in (poll_chunks or {}).items():uc.mem_write(a,b)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    ctx,sp,stop=0x100059c4,0x10004e20,0x10001020
    put(0x10007744,3);put(0x10004b5c,3);put(0x10000008,100)
    put(0x200023e8,9,9,0x002a69c0,20<<16);put(0x2000d48c,4,9)
    put(0x20003cac,0,0,0,1,9,3,1,0)
    put(0x2000d480,1,9,0x8040 if fault=='status' else 0x8000)
    put(0x2000d4cc,int(fault=='writer'));put(ctx+0x148,0x2000d000,0x2000c800)
    writes=[];pending=[]
    def write(m,kind,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert any(b<=a and a+n<=b+s for b,s in ((0x20003cac,32),(0x2000d4d4,32),
            (0x2000d000,32),(0x2000c808,8),(0x400061b0,4)))
        writes.append((a,v))
        if a==0x2000d010 and fault=='setup':put(0x400061ac,1)
        if a==0x400061b0:
            assert v==1
            pending.extend([(a,1 if fault=='wait' else 0),
                (0x400061b8,0 if fault=='complete' else 1),(0x400061bc,int(fault=='complete'))])
    def instruction(m,a,n,user):
        while pending:
            a,v=pending.pop(0);put(a,v)
    uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_CODE,instruction)
    for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,2 if fault=='identity' else 1),
                (UC_ARM_REG_R2,9),(UC_ARM_REG_R3,int(fault!='proof')),
                (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,int(fault=='mask'))):uc.reg_write(r,v)
    uc.emu_start(0x1402fa01,stop,count=5000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
    expected={None:1,'wait':0,'complete':2,'setup':0xffffffff}.get(fault,0xfffffffe)
    assert uc.reg_read(UC_ARM_REG_R0)==expected
    assert sum(a==0x400061b0 for a,v in writes)==int(fault in (None,'wait','complete'))
    assert bytes(uc.mem_read(0x20003cac+12,12))==struct.pack('<III',1,9,3)
    if fault in ('proof','writer','mask','identity','status'):assert not writes
    else:
        assert bytes(uc.mem_read(0x2000d4d4,8))==struct.pack('<II',2,9)
        assert bytes(uc.mem_read(0x2000d000,32))==struct.pack('<8I',1,0x8080,0,0,0,0,0,0)
    if poll_chunks is not None:
        assert fault=='wait'
        owner=bytes(uc.mem_read(0x20003cac,32))
        clock=bytes(uc.mem_read(0x2000d4e4,8))
        start=len(writes)
        put(0x400061b0,int(followup=='budget'))
        put(0x400061b8,int(followup=='active'))
        put(0x400061bc,int(followup=='complete'))
        put(0x10000008,110 if followup=='timeout' else 101)
        if followup=='setup':put(0x400061ac,1)
        if followup=='epoch':put(0x200023e8,10)
        expected={'active':[1],'complete':[2],'timeout':[4],'setup':[3],
                  'epoch':[3],'budget':[0,0,4,4]}[followup]
        for result in expected:
            for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,2),(UC_ARM_REG_R2,9),
                        (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):uc.reg_write(r,v)
            uc.emu_start(0x1402ea21,stop,count=2000)
            assert uc.reg_read(UC_ARM_REG_PC)==stop
            assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==0
            assert uc.reg_read(UC_ARM_REG_R0)==result
        # Follow-up changes observer state only: never descriptors, MMIO,
        # ownership, or the original deadline, including on failure.
        assert all(0x2000d4dc<=a<0x2000d4f4 for a,v in writes[start:])
        assert bytes(uc.mem_read(0x20003cac,32))==owner
        assert bytes(uc.mem_read(0x2000d4e4,8))==clock
        assert sum(a==0x400061b0 for a,v in writes)==1
