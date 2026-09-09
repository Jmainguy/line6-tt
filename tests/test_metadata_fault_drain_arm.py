import struct,subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def drain_code(tmp_path_factory):
    folder=tmp_path_factory.mktemp('fault-drain-arm');outputs=[]
    for name in ('a','b'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-mno-unaligned-access','-Wall','-Wextra','-Werror',
            '-c',str(ROOT/'tests/metadata_fault_drain_arm.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-fault-drain-arm.ld'),str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0]==outputs[1];print('fault drain bytes',len(outputs[0]));return outputs[0]
@pytest.mark.parametrize('fault',[None,'mask','task','writer','epoch','timeout','owner','pending','retry'])
def test_drain(drain_code,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402d000,0x3000),(0x40006000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x1402d100,drain_code)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(0x10007744,4 if fault=='task' else 3);put(0x10004b5c,3)
    put(0x200023e8,10 if fault=='epoch' else 9);put(0x10000008,100)
    put(0x2000d48c,3,9);put(0x2000d4cc,int(fault=='writer'))
    put(0x20003cac,2,9,2,1,9,3,2,1);put(0x2000d500,1,1,1,1,0,2,9)
    saved=bytes(uc.mem_read(0x20003cac,32));sp,stop=0x10004e20,0x10001020;writes=[]
    def write(m,access,a,n,v,u):
        if sp-384<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert (0x2000d51c<=a and a+n<=0x2000d56c) or (a==0x400061b4 and v in (1,0x10000))
        if a==0x400061b4:writes.append(v)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    def call(action):
        for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,action),(UC_ARM_REG_R2,9),
            (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,int(fault=='mask'))):uc.reg_write(r,v)
        uc.emu_start(0x1402d101,stop,count=5000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
        return uc.reg_read(UC_ARM_REG_R0)
    admitted=fault not in ('mask','task','writer','epoch')
    assert call(0)==(1 if admitted else 0xffffffff)
    if not admitted:assert not writes;return
    assert call(0)==0
    if fault=='timeout':put(0x10000008,110)
    if fault=='owner':put(0x20003cac,3)
    if fault=='pending':put(0x400061b4,1)
    if fault=='retry':put(0x400061b8,1)
    result=call(1)
    if fault in ('timeout','owner'):assert result==2 and not writes
    else:
        assert result==0 and writes==([1,0x10000] if fault=='retry' else [0x10000])
        put(0x400061b4,0);put(0x400061b8,0)
        assert call(1)==1
    if fault!='owner':assert bytes(uc.mem_read(0x20003cac,32))==saved
    assert bytes(uc.mem_read(0x2000d48c,8))==struct.pack('<II',3,9)
