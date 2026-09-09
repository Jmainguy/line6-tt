"""Real ARM orchestration; callback effects are deliberately modeled."""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,
    UC_ARM_REG_SP,UC_ARM_REG_PC,UC_ARM_REG_LR,UC_ARM_REG_PRIMASK)

ROOT=Path(__file__).resolve().parents[1]
ENTRY,END=0x1402d400,0x10001000
PUB,CAP,EPOCH,SUB,OBS,IO,CTX,SP=(0x20000000+i for i in (0,32,48,64,128,160,192,2048))
READ,WRITE,CLOCK,BARRIER=0x10001100,0x10001110,0x10001120,0x10001130

@pytest.fixture(scope='module',params=['isolated','combined'])
def transmit(tmp_path_factory,request):
    if request.param=='combined':
        sys.path.insert(0,str(ROOT/'tests'))
        from test_reader_cancel_combined import combined
        base=combined('--with-spifi-metadata-observer')
        one=combined('--with-spifi-metadata-transmit')
        two=combined('--with-spifi-metadata-transmit')
        assert {p.name for p in one.glob('*.bin')}=={p.name for p in base.glob('*.bin')} | {'metadata-transmit.bin'}
        for p in base.glob('*.bin'):
            assert p.read_bytes()==(one/p.name).read_bytes(),p.name
        for p in one.glob('*.bin'):
            assert p.read_bytes()==(two/p.name).read_bytes(),p.name
        code=(one/'metadata-transmit.bin').read_bytes()
        assert len(code)==1184
        elf=one/'ahb-state.elf'
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        symbols={line.split()[2]:int(line.split()[0],16) for line in
            subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(line.split())==3}
        assert symbols['tt_metadata_transmit_probe']==ENTRY
        frames={line.split('\t')[0].split(':')[-1]:int(line.split('\t')[1])
                for line in (one/'metadata_transmit.su').read_text().splitlines()}
        assert frames=={'tt_metadata_transmit_probe':96,'tt_setup_capture_matches':0,'tt_submission_valid':8}
        return code,frames
    directory=tmp_path_factory.mktemp('transmit-arm'); builds=[]
    for name in ['one','two']:
        obj,elf,binary=(directory/(name+suffix) for suffix in ['.o','.elf','.bin'])
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-fstack-usage','-Wall','-Wextra','-Werror','-c',
            str(ROOT/'tests/metadata_transmit_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-transmit-probe.ld'),
            str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary',str(elf),str(binary)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        frames={line.split('\t')[0].split(':')[-1]:int(line.split('\t')[1])
                for line in (directory/(name+'.su')).read_text().splitlines()}
        builds.append((binary.read_bytes(),frames))
    assert builds[0]==builds[1]
    assert len(builds[0][0])==1184
    assert builds[0][1]=={'tt_metadata_transmit_probe':96,
        'tt_setup_capture_matches':0,'tt_submission_valid':8}
    print('ARM transmit bytes:',len(builds[0][0]),'frames:',builds[0][1])
    return builds[0]

CASES=['active','wait','complete','failed-prime','busy','bad-base','timeout','stale','unowned'] + [f'write-{i}' for i in range(1,12)] + [f'setup-{i}' for i in range(1,6)]

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('case',CASES)
def test_arm_transmit(transmit,case,mask):
    code,frames=transmit
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x1402d000,0x3000);uc.mem_map(0x10001000,0x1000);uc.mem_map(0x20000000,0x1000)
    uc.mem_write(ENTRY,code)
    uc.mem_write(PUB,struct.pack('<II',9,1))
    uc.mem_write(CAP,struct.pack('<III',8 if case=='stale' else 9,0x002a69c0,20<<16))
    uc.mem_write(EPOCH,struct.pack('<I',9))
    uc.mem_write(IO,struct.pack('<4I',READ|1,WRITE|1,CLOCK|1,BARRIER|1))
    uc.mem_write(SP,struct.pack('<6I',OBS,int(case!='unowned'),10,2,IO,CTX))
    writes=[]; reads=[]; barriers=[];clocks=[];setups=[];low=[SP]
    failwrite=int(case.split('-')[1]) if case.startswith('write-') else 0
    setupon=int(case.split('-')[1]) if case.startswith('setup-') else 0
    def instruction(machine,address,size,user):
        if address not in (READ,WRITE,CLOCK,BARRIER):return
        assert machine.reg_read(UC_ARM_REG_SP)%8==0
        assert machine.reg_read(UC_ARM_REG_R0)==CTX
        target=machine.reg_read(UC_ARM_REG_R1)
        value=0;primed=len(writes)==11
        if address==READ:
            reads.append(target)
            if target==0x400061ac:
                setups.append(target);value=int(len(setups)==setupon)
            elif target==0x400061b0:value=0x10000 if case=='busy' or (primed and case=='wait') else 0
            elif target==0x400061b8:value=0x10000 if primed and case not in ('complete','failed-prime') else 0
            elif target==0x400061b4:value=0
            elif target==0x400061bc:value=0x10000 if primed and case=='complete' else 0
            elif target==0x10005b0c:value=0 if case=='bad-base' else 0x2000d000
            elif target==0x10005b10:value=0x2000c800
            elif target==0x2000c84c:value=0x5a5a5a5a
            else:assert False,hex(target)
        elif address==WRITE:
            value=machine.reg_read(UC_ARM_REG_R2);writes.append((target,value))
            expected_addresses=[0x2000d020+4*i for i in range(8)]+[0x2000c848,0x2000c84c,0x400061b0]
            assert target==expected_addresses[len(writes)-1]
            if len(writes)==11:assert len(barriers)==1 and value==0x10000
            value=int(len(writes)!=failwrite)
        elif address==CLOCK:
            clocks.append(address);value=120 if case=='timeout' and len(clocks)>1 else 101
        else:barriers.append(address);assert len(writes)>=10
        machine.reg_write(UC_ARM_REG_R0,value)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        assert (PUB<=address and address+size<=PUB+8 or SUB<=address and address+size<=SUB+32 or
                OBS<=address and address+size<=OBS+24 or SP-256<=address and address+size<=SP)
        if address>=SP-256:low[0]=min(low[0],address)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for reg,value in [(UC_ARM_REG_R0,PUB),(UC_ARM_REG_R1,CAP),(UC_ARM_REG_R2,EPOCH),
        (UC_ARM_REG_R3,SUB),(UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1),(UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,value)
    uc.emu_start(ENTRY|1,END,count=4000)
    assert uc.reg_read(UC_ARM_REG_PC)==END
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    rejected=case in ('busy','bad-base','stale','unowned','setup-1')
    want=-2 if rejected else {'active':1,'wait':0,'complete':2}.get(case,-1)
    assert uc.reg_read(UC_ARM_REG_R0)==want&0xffffffff
    assert len(reads)<=15 and len(writes)<=11 and len(clocks)<=4 and len(barriers)<=2
    sub=struct.unpack('<8I',uc.mem_read(SUB,32))
    if rejected:assert not writes and sub==(0,)*8
    else:assert sub[:5]==(0,0,0,1,9) and sub[5] in (1,2) and sub[6:]==(1,0)
    if failwrite:assert len(writes)==failwrite
    if case=='setup-2':assert not writes
    if case in ('setup-3','timeout'):assert len(writes)==10
    if len(writes)==11:
        assert [v for _,v in writes[:8]]==[1,0x148080,0x10005a2e,0x10006000,0x10006000,0x10006000,0x10006000,0]
        assert writes[8:]==[(0x2000c848,0x2000d020),(0x2000c84c,0x5a5a5a1a),(0x400061b0,0x10000)]
    assert bytes(uc.mem_read(PUB+4,4))==struct.pack('<I',int(case=='unowned'))
    assert SP-low[0]<=sum(frames.values())
