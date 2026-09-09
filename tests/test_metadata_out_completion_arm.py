import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def completion_code(tmp_path_factory):
    folder=tmp_path_factory.mktemp('out-completion-arm');builds=[]
    for name in ('a','b'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_out_completion_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-out-completion-arm.ld'),str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        builds.append(binary.read_bytes())
    assert builds[0]==builds[1];print('OUT completion bytes',len(builds[0]));return builds[0]

@pytest.mark.parametrize('fault',[None,'mask','unprivileged','proof','truthy','serial','epoch',
    'lease','prepared','captured','bound','full','error','active','residual'])
def test_out_completion_arm(completion_code,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402d000,0x3000)):uc.mem_map(a,n)
    uc.mem_write(0x1402d100,completion_code)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(0x20003cac,2,9,1 if fault=='prepared' else 2,1,9,3,2,0)
    put(0x20003ccc,int(fault=='bound'),1)
    put(0x2000d48c,2 if fault=='lease' else 4,9)
    put(0x2000384c+96,1,9,3,9 if fault=='full' else 1,0,8 if fault=='full' else 0,0)
    if fault=='captured':put(0x2000d4f4,1,9,0x8000)
    before_in=bytes(uc.mem_read(0x20003cac+12,12))
    before_active=bytes(uc.mem_read(0x2000384c+96,12))
    sp,stop=0x10004e20,0x10001020;writes=[]
    def write(m,kind,a,n,v,user):
        if sp-256<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert any(b<=a and a+n<=b+s for b,s in ((0x20003cac,32),(0x2000384c,124),
            (0x20003ccc,8),(0x2000d4f4,12)))
        writes.append((a,n))
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    original={'error':0x8040,'active':0x8080,'residual':0x18000}.get(fault,0x8000)
    uc.reg_write(UC_ARM_REG_CONTROL,int(fault=='unprivileged'))
    for r,v in ((UC_ARM_REG_R0,original),(UC_ARM_REG_R1,3 if fault=='serial' else 2),
        (UC_ARM_REG_R2,10 if fault=='epoch' else 9),
        (UC_ARM_REG_R3,0 if fault=='proof' else 2 if fault=='truthy' else 1),
        (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,int(fault!='mask'))):uc.reg_write(r,v)
    visible_mask=uc.reg_read(UC_ARM_REG_PRIMASK)
    uc.emu_start(0x1402d101,stop,count=3000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==visible_mask
    accepted=fault in (None,'error','active','residual')
    assert uc.reg_read(UC_ARM_REG_R0)==int(accepted)
    assert bytes(uc.mem_read(0x20003cac+12,12))==before_in
    assert bytes(uc.mem_read(0x2000384c+96,12))==before_active
    if accepted:
        assert bytes(uc.mem_read(0x2000d4f4,12))==struct.pack('<III',2,9,original)
        assert bytes(uc.mem_read(0x2000384c,12))==struct.pack('<III',2,9,2)
        assert bytes(uc.mem_read(0x20003ccc,8))==struct.pack('<II',2,1)
    elif fault=='full':
        assert bytes(uc.mem_read(0x20003cac+28,4))==struct.pack('<I',1)
        assert bytes(uc.mem_read(0x2000384c+120,4))==struct.pack('<I',1)
        assert bytes(uc.mem_read(0x2000d4f4,12))==struct.pack('<III',2,9,original)
    else:assert not writes
