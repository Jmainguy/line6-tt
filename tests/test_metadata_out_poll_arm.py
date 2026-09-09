import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def poll_code(tmp_path_factory):
    folder=tmp_path_factory.mktemp('out-poll');builds=[]
    for name in ('a','b'):
        obj,elf=folder/(name+'.o'),folder/(name+'.elf')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
          '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
          '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_out_poll_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-out-poll-arm.ld'),str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        chunks={}
        for section,a in [('out_poll_core',0x1402d8a0),('out_poll_entry',0x1402ea20),('out_poll_util',0x1402ef10)]:
            binary=folder/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[a]=binary.read_bytes()
        builds.append(chunks)
    assert builds[0]==builds[1];print('poll sizes',[(hex(a),len(b)) for a,b in builds[0].items()])
    return builds[0]

@pytest.mark.parametrize('fault',[None,'timeout','epoch','setup','identity','mask','writer','active','complete'])
def test_poll(poll_code,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402d000,0x3000),(0x40006000,0x1000)):uc.mem_map(a,n)
    for a,b in poll_code.items():uc.mem_write(a,b)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    sp,stop=0x10004e20,0x10001020
    put(0x10007744,3);put(0x10004b5c,3);put(0x2000d48c,4,9)
    put(0x2000d4cc,int(fault=='writer'));put(0x200023e8,10 if fault=='epoch' else 9)
    put(0x20003cac,2,9,2,1,9,3,2,0);put(0x2000d4dc,2,9,100,10,3,0)
    put(0x10000008,110 if fault=='timeout' else 101)
    put(0x400061ac,int(fault=='setup'));put(0x400061b0,0 if fault in ('active','complete') else 1)
    put(0x400061b8,int(fault=='active'));put(0x400061bc,int(fault=='complete'))
    before=bytes(uc.mem_read(0x20003cac,32))
    def write(m,access,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert 0x2000d4dc<=a and a+n<=0x2000d4f4
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    def call():
        for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,3 if fault=='identity' else 2),
                    (UC_ARM_REG_R2,9),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),
                    (UC_ARM_REG_PRIMASK,int(fault=='mask'))):uc.reg_write(r,v)
        uc.emu_start(0x1402ea21,stop,count=2000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
        return uc.reg_read(UC_ARM_REG_R0)
    assert call()=={None:0,'timeout':4,'epoch':3,'setup':3,'active':1,'complete':2}.get(fault,0xffffffff)
    if fault is None:assert call()==0 and call()==4 and call()==4
    assert bytes(uc.mem_read(0x20003cac,32))==before
    assert bytes(uc.mem_read(0x2000d4dc+8,8))==struct.pack('<II',100,10)
