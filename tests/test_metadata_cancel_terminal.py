"""Terminal ABI only; atomic quiescence/retirement leaf is explicitly modeled."""
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def terminal(tmp_path_factory):
    folder=tmp_path_factory.mktemp('cancel-terminal');results=[]
    for label in ('one','two'):
        obj,elf,binary=[folder/(label+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mthumb','-mcpu=cortex-m3','-c',
            str(ROOT/'tests/metadata_cancel_terminal.S'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','-T',str(ROOT/'tests/metadata-cancel-terminal.ld'),str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','--dump-section',f'.terminal={binary}',str(elf)],check=True)
        results.append(binary.read_bytes())
    assert results[0]==results[1]
    return results[0]


@pytest.mark.parametrize('sp',[0x10004e18,0x10004e1c])
@pytest.mark.parametrize('status,context,finish',[(1,0x100059c4,1),(1,0x100059c4,0),
    (1,0x100059c4,2),(1,0x100059c4,0xffffffff),(2,0x100059c4,1),(1,0,1)])
def test_terminal_saved_identity_and_no_mailbox_release(terminal,sp,status,context,finish):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x10000);uc.mem_map(0x1402c000,0x1000)
    uc.mem_write(0x1402c000,terminal)
    called=[]
    def code(u,a,n,d):
        if a!=0x10001020:return
        assert u.reg_read(UC_ARM_REG_SP)%8==0
        called.append(tuple(u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)))
        # Model an ABI-conforming atomic decision, not physical quiescence.
        u.reg_write(UC_ARM_REG_R0,finish)
        for r in (UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12):u.reg_write(r,0xdeadbeef)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    def write(u,access,a,n,v,d):assert sp-32<=a and a+n<=sp
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for r,v in [(UC_ARM_REG_R0,status),(UC_ARM_REG_R1,context),(UC_ARM_REG_R2,123),
        (UC_ARM_REG_R3,9),(UC_ARM_REG_R4,0x100059c4),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,0x10001111)]:uc.reg_write(r,v)
    success=status==1 and context==0x100059c4 and finish==1
    stop=0x10001040 if success else 0x10001060
    uc.emu_start(0x1402c001,stop,count=300)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert called==([(status,context,123,9)] if status==1 and context==0x100059c4 else [])
    assert uc.reg_read(UC_ARM_REG_R4)==0x100059c4
    if not success:
        assert (uc.reg_read(UC_ARM_REG_R0),uc.reg_read(UC_ARM_REG_R1))==(context,0x10004e5c)


@pytest.fixture(scope='module')
def worker_chain(tmp_path_factory):
    folder=tmp_path_factory.mktemp('cancel-worker-terminal')
    objects=[]
    for source in ('metadata_cancel_terminal','metadata_cancel_flush_worker'):
        obj=folder/(source+'.o')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mthumb','-mcpu=cortex-m3',
            '-c',str(ROOT/'tests'/f'{source}.S'),'-o',str(obj)],check=True)
        objects.append(str(obj))
    elf=folder/'chain.elf'
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-cancel-terminal.ld'),
        *objects,'-o',str(elf)],check=True)
    result={}
    for section,address in (('.terminal',0x1402c000),('.worker',0x1402c100)):
        binary=folder/(section+'.bin')
        subprocess.run(['llvm-objcopy','--dump-section',f'{section}={binary}',str(elf)],check=True)
        result[address]=binary.read_bytes()
    return result


@pytest.mark.parametrize('sp',[0x10004e18,0x10004e1c])
@pytest.mark.parametrize('initial,replies,finish',[
    (1,(1,),1),(1,(0,0,0,0,1),1),(1,(0,0,0,0,0),1),
    (1,(2,),1),(1,(0,2),1),(1,(1,),0),(2,(),1)])
def test_worker_terminal_chain(worker_chain,sp,initial,replies,finish):
    """Real worker and terminal, modeled flush/retirement leaves; no DMA proof."""
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x10000);uc.mem_map(0x1402c000,0x1000)
    for address,data in worker_chain.items():uc.mem_write(address,data)
    calls=[];decisions=[]
    def code(u,a,n,d):
        if a not in (0x10001080,0x10001020):return
        assert u.reg_read(UC_ARM_REG_SP)%8==0
        if a==0x10001080:
            assert u.reg_read(UC_ARM_REG_R0)==1
            value=replies[len(calls)]
            calls.append(value)
        else:
            decisions.append(tuple(u.reg_read(r) for r in
                (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)))
            value=finish
        for r in (UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R12):
            u.reg_write(r,0xdeadbeef)
        u.reg_write(UC_ARM_REG_R0,value)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    def write(u,access,a,n,v,d):assert sp-64<=a and a+n<=sp
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    saved={UC_ARM_REG_R4:0x100059c4,UC_ARM_REG_R5:0x55555555,
        UC_ARM_REG_R6:0x66666666,UC_ARM_REG_LR:0x10001111}
    for r,v in {**saved,UC_ARM_REG_R0:initial,UC_ARM_REG_R2:123,
        UC_ARM_REG_R3:9,UC_ARM_REG_SP:sp}.items():uc.reg_write(r,v)
    finished=bool(replies and replies[-1]==1)
    success=finished and finish==1
    stop=0x10001040 if success else 0x10001060
    uc.emu_start(0x1402c101,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert calls==list(replies)
    assert decisions==([(1,0x100059c4,123,9)] if finished else [])
    for r,v in saved.items():assert uc.reg_read(r)==v
    if not success:
        assert (uc.reg_read(UC_ARM_REG_R0),uc.reg_read(UC_ARM_REG_R1))==(0x100059c4,0x10004e5c)
