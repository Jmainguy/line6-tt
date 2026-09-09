"""Actual ARM ABI, callbacks modeled; no physical USB controller claim."""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS,
                     UC_HOOK_CODE, UC_HOOK_MEM_WRITE)
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK)

ROOT=Path(__file__).resolve().parents[1]
STATE,SUB,IO,CONTEXT,SP,END=0x20000000,0x20000100,0x20000200,0x20000300,0x20000800,0x1000f000
READ,CLOCK=0x1000e000,0x1000e010

@pytest.fixture(scope='module', params=['isolated','spifi'])
def observer(tmp_path_factory,request):
    if request.param=='spifi':
        sys.path.insert(0,str(ROOT/'tests'))
        from test_reader_cancel_combined import combined
        base=combined('--with-ram-metadata-descriptor')
        one=combined('--with-spifi-metadata-observer')
        two=combined('--with-spifi-metadata-observer')
        assert {p.name for p in one.glob('*.bin')}=={p.name for p in base.glob('*.bin')} | {
            'metadata-observer.bin','metadata-observer-state.bin'}
        for p in base.glob('*.bin'):
            assert p.read_bytes()==(one/p.name).read_bytes(),p.name
        for p in one.glob('*.bin'):
            assert p.read_bytes()==(two/p.name).read_bytes(),p.name
        assert (one/'metadata-observer-state.bin').read_bytes()==bytes(24)
        code=(one/'metadata-observer.bin').read_bytes()
        assert len(code)==460
        elf=one/'ahb-state.elf'
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        symbols={line.split()[2]:int(line.split()[0],16) for line in
            subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(line.split())==3}
        assert symbols['tt_observer_begin_probe']==0x1402d100
        assert symbols['tt_metadata_observer_state']==0x10017fd0
        frames={line.split('\t')[0].split(':')[-1]:int(line.split('\t')[1])
                for line in (one/'metadata_observer.su').read_text().splitlines()}
        assert frames=={'tt_observer_begin_probe':32,'tt_observer_step_probe':32,'tt_submission_valid':8}
        return code,symbols,frames
    directory=tmp_path_factory.mktemp('observer-arm')
    results=[]
    for name in ['one','two']:
        obj,elf,binary=(directory/(name+suffix) for suffix in ['.o','.elf','.bin'])
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
            '-mthumb','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
            '-mno-unaligned-access','-fstack-usage','-Wall','-Wextra','-Werror','-c',
            str(ROOT/'tests/metadata_prime_observer_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',
            str(ROOT/'tests/metadata-prime-observer-probe.ld'),str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary',str(elf),str(binary)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        symbols={line.split()[2]:int(line.split()[0],16) for line in
            subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(line.split())==3}
        frames={line.split('\t')[0].split(':')[-1]:int(line.split('\t')[1])
                for line in (directory/(name+'.su')).read_text().splitlines()}
        results.append((binary.read_bytes(),symbols,frames))
    assert results[0]==results[1]
    assert len(results[0][0])==460
    assert results[0][2]=={'tt_observer_begin_probe':32,
        'tt_observer_step_probe':32,'tt_submission_valid':8}
    print('ARM observer bytes:',len(results[0][0]),'frames:',results[0][2])
    return results[0]

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('scenario',['active','wait','complete','setup-first','setup-last',
    'failed-prime','expired','expired-during','epoch','serial','budget'])
def test_arm_observation(observer,mask,scenario):
    code,symbols,frames=observer
    STATE=symbols.get('tt_metadata_observer_state',0x20000000)
    address=symbols['tt_observer_begin_probe']
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10008000,0x8000); uc.mem_map(0x20000000,0x1000)
    if address>=0x14000000:
        uc.mem_map(0x1402d000,0x1000)
        uc.mem_map(0x10017000,0x1000)
    uc.mem_write(address,code)
    sub=struct.pack('<8I',0,0,0,1,9,2,1,0)
    uc.mem_write(SUB,sub)
    uc.mem_write(IO,struct.pack('<III',READ|1,0,CLOCK|1))
    uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    # Real begin: 8-byte token in r2/r3; three scalar arguments on stack.
    uc.mem_write(SP,struct.pack('<III',100,10,1 if scenario=='budget' else 2))
    for reg,value in [(UC_ARM_REG_R0,STATE),(UC_ARM_REG_R1,SUB),(UC_ARM_REG_R2,1),
        (UC_ARM_REG_R3,9),(UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1)]:uc.reg_write(reg,value)
    uc.emu_start(symbols['tt_observer_begin_probe']|1,END,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==END and uc.reg_read(UC_ARM_REG_R0)==1
    assert uc.reg_read(UC_ARM_REG_SP)==SP
    if scenario=='serial':uc.mem_write(STATE,struct.pack('<I',2))
    values=[0,0,0x10000,0,0]
    if scenario in ('wait','budget'):values[1]=0x10000
    if scenario=='complete':values[2:4]=[0,0x10000]
    if scenario=='failed-prime':values[2]=0
    if scenario=='setup-first':values[0]=1
    if scenario=='setup-last':values[4]=1
    reads=[]; clocks=[]; low=[SP]
    def instruction(machine,address,size,user):
        if address not in (READ,CLOCK):return
        assert machine.reg_read(UC_ARM_REG_SP)%8==0
        assert machine.reg_read(UC_ARM_REG_R0)==CONTEXT
        if address==READ:
            expected=[0x400061ac,0x400061b0,0x400061b8,0x400061bc,0x400061ac]
            assert machine.reg_read(UC_ARM_REG_R1)==expected[len(reads)]
            value=values[len(reads)];reads.append(address)
        else:
            value=110 if scenario=='expired' or (scenario=='expired-during' and clocks) else 101
            clocks.append(address)
        machine.reg_write(UC_ARM_REG_R0,value)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        assert STATE<=address and address+size<=STATE+24 or SP-128<=address and address+size<=SP
        if address>=SP-128:low[0]=min(low[0],address)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.mem_write(SP,struct.pack('<I',CONTEXT))
    for reg,value in [(UC_ARM_REG_R0,STATE),(UC_ARM_REG_R1,SUB),
        (UC_ARM_REG_R2,10 if scenario=='epoch' else 9),(UC_ARM_REG_R3,IO),
        (UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1)]:uc.reg_write(reg,value)
    uc.emu_start(symbols['tt_observer_step_probe']|1,END,count=1500)
    expected={'active':1,'wait':0,'complete':2,'setup-first':3,'setup-last':3,'epoch':3}.get(scenario,4)
    assert uc.reg_read(UC_ARM_REG_PC)==END
    assert uc.reg_read(UC_ARM_REG_R0)==expected
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert bytes(uc.mem_read(SUB,32))==sub
    assert len(reads)==(0 if scenario in ('expired','epoch','serial') else 1 if scenario=='setup-first' else 5)
    assert len(clocks)<=2
    assert SP-low[0]<=frames['tt_observer_step_probe']+frames['tt_submission_valid']
