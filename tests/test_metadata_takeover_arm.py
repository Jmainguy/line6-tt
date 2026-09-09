"""Actual ARM takeover adapter, explicit controller/producer-exclusion model."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def takeover_code(tmp_path_factory):
    folder=tmp_path_factory.mktemp('takeover-arm');outputs=[]
    for name in ('first','second'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-Wall','-Wextra','-Werror','-fstack-usage','-c',str(ROOT/'tests/metadata_takeover_arm_probe.c'),
            '-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-takeover-arm.ld'),
            str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0]==outputs[1]
    print('takeover adapter bytes',len(outputs[0]))
    return outputs[0]

@pytest.mark.parametrize('fault',[None,'proof','truthy','context','action','task','mask',
    'handler','privilege','basepri','faultmask','epoch','timeout','busy','writer'])
def test_takeover_arm(takeover_code,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402f000,0x1000),(0x40006000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x1402f300,takeover_code)
    def put(a,v):uc.mem_write(a,struct.pack('<I',v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    state,sp,stop=0x2000d48c,0x10004e20,0x10001020
    put(0x10007744,4 if fault=='task' else 3);put(0x10004b5c,3)
    put(0x10000008,100);put(0x200023e8,9)
    put(0x2000d4cc,int(fault=='writer'))
    writes=[]
    def write(m,access,a,n,v,user):
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1 or sp-256<=a<sp
        if a>=0x40006000:
            assert a==0x400061b4 and n==4 and v in (1,0x10000)
            writes.append(v)
        else:assert sp-256<=a and a+n<=sp or state<=a and a+n<=state+64
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    def call(begin):
        regs={UC_ARM_REG_R0:0 if fault=='context' else 0x100059c4,
            UC_ARM_REG_R1:3 if fault=='action' else begin,
            UC_ARM_REG_R2:0 if fault=='proof' else 2 if fault=='truthy' else 1,
            UC_ARM_REG_SP:sp,UC_ARM_REG_LR:stop|1,UC_ARM_REG_PRIMASK:int(fault=='mask'),
            UC_ARM_REG_IPSR:16 if fault=='handler' else 0,UC_ARM_REG_CONTROL:int(fault=='privilege'),
            UC_ARM_REG_BASEPRI:128 if fault=='basepri' else 0,UC_ARM_REG_FAULTMASK:int(fault=='faultmask')}
        for r,v in regs.items():uc.reg_write(r,v)
        uc.emu_start(0x1402f301,stop,count=3000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
        return uc.reg_read(UC_ARM_REG_R0)
    result=call(1)
    if fault not in (None,'epoch','timeout','busy'):
        assert result==0xffffffff and bytes(uc.mem_read(state,64))==bytes(64) and not writes
        return
    assert result==1 and not writes
    assert call(1)==0xffffffff # no deadline extension by reinitialization
    assert call(0)==1 and writes==[1,0x10000]
    put(0x400061b4,0) # hardware completes the commanded flush, not a software store
    if fault=='epoch':put(0x200023e8,10)
    if fault=='timeout':put(0x10000008,110)
    if fault=='busy':put(0x400061b0,1)
    result=call(0)
    if fault=='busy':
        for _ in range(4):result=call(0) if get(state)==1 else result
    assert result==(2 if fault is None else 3)
    retained=bytes(uc.mem_read(state,64));before=list(writes)
    assert call(0)==0xffffffff and bytes(uc.mem_read(state,64))==retained and writes==before
