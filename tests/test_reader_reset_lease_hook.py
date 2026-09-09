"""Actual reset interception; epoch/policy effects and reset body not modeled."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def hook(tmp_path_factory):
    directory=tmp_path_factory.mktemp('reset-lease');builds=[]
    for name in ('one','two'):
        obj=directory/(name+'.o');elf=directory/(name+'.elf')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-DTT_SETUP_OBSERVER','-DTT_RESET_LEASE_GUARD','-c',
            str(ROOT/'tests/reader_usb_reset_hook.S'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-reset-lease-hook.ld'),
            str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','-u',str(elf)],text=True).strip()
        chunks={}
        for section,address in (('patch',0x100125b6),('hook',0x1001731c)):
            binary=directory/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        builds.append(chunks)
    assert builds[0]==builds[1]
    return builds[0]


@pytest.mark.parametrize('phase',[0,1,2,3,4,5,0xffffffff])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('skew',[0,4])
def test_reset_revokes_before_callbacks_and_stock_reset(hook,phase,mask,skew):
    execute_reset_hook(hook,phase,mask,skew)


def execute_reset_hook(hook,phase,mask,skew,callbacks=(0x10001040,0x10001060)):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),
        (0x2000d000,0x1000),(0x1402d000,0x3000)):uc.mem_map(a,n)
    for a,b in hook.items():uc.mem_write(a,b)
    lease=0x2000d48c;sp=0x10007000-skew
    before=struct.pack('<I',phase)+bytes(range(1,65))
    uc.mem_write(lease,before)
    expected=struct.pack('<I',3 if phase else 0)+before[4:]
    regs={UC_ARM_REG_R0:0x100059c4,UC_ARM_REG_R1:11,UC_ARM_REG_R2:22,
        UC_ARM_REG_R3:33,UC_ARM_REG_R4:44,UC_ARM_REG_R12:1212}
    for r,v in regs.items():uc.reg_write(r,v)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    calls=[];writes=[]
    def instruction(m,a,n,user):
        if a in callbacks:
            assert bytes(m.mem_read(lease,68))==expected
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            calls.append(a)
            # ABI-clobber caller-saved registers as real helpers may do.
            for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12):m.reg_write(r,0xabcd)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,user):
        if sp-64<=a and a+n<=sp:return
        assert a==lease and n==4 and v==3 and phase!=0
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        writes.append(a)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(0x100125b7,0x10011914,count=100)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10011914
    assert calls==list(callbacks)
    assert writes==([lease] if phase else [])
    assert bytes(uc.mem_read(lease,68))==expected
    assert all(uc.reg_read(r)==v for r,v in regs.items())
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_LR)==0x100125bb
