"""Full-linked code and real loads/stores; controller transitions are fixtures."""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_PRIMASK
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_cancel_combined import combined
CTX,SP,END=0x100059c4,0x10007000,0x10001000

@pytest.fixture(scope='module',params=['direct','aligned'])
def fixed(request):
    aligned=request.param=='aligned'
    base=combined('--with-spifi-metadata-task-io' if aligned else '--with-spifi-metadata-task-account')
    option='--with-spifi-metadata-task-entry' if aligned else '--with-spifi-metadata-task-io'
    one=combined(option);two=combined(option)
    additions={'metadata-task-entry.bin'} if aligned else {'metadata-task-start.bin','metadata-io.bin'}
    assert {p.name for p in one.glob('*.bin')}=={p.name for p in base.glob('*.bin')} | additions
    for p in base.glob('*.bin'):assert p.read_bytes()==(one/p.name).read_bytes(),p.name
    for p in one.glob('*.bin'):assert p.read_bytes()==(two/p.name).read_bytes(),p.name
    elf=one/'ahb-state.elf'
    assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
    symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(l.split())==3}
    sections=[]
    for address,name,size in [(0x1402d400,'metadata-transmit',1184),(0x1402da00,'metadata-task-account',336),
                             (0x1402dc00,'metadata-task-start',220),(0x1402dd00,'metadata-io',348)]:
        data=(one/(name+'.bin')).read_bytes();assert len(data)==size;sections.append((address,data))
    if aligned:
        data=(one/'metadata-task-entry.bin').read_bytes()
        assert len(data)==38
        assert symbols['tt_metadata_task_aligned_entry']==0x1402df00
        sections.append((0x1402df00,data))
    return sections,symbols,aligned

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('alignment',[0,4])
@pytest.mark.parametrize('case',['active','wait','complete','failed','setup-during','setup-after','setup-account','busy','legacy','unowned'])
def test_actual_io(fixed,mask,alignment,case):
    sections,symbols,aligned=fixed
    if not aligned and alignment:pytest.skip('direct C entry requires eight-byte SP alignment')
    SP=0x10007000+alignment
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for address,size in [(0x1402d000,0x3000),(0x10000000,0x20000),(0x20002000,0x2000),(0x2000c000,0x2000),(0x40006000,0x1000)]:uc.mem_map(address,size)
    for address,data in sections:uc.mem_write(address,data)
    def word(a,v):uc.mem_write(a,struct.pack('<I',v))
    word(0x10007744,3);word(0x10004b5c,3)
    word(CTX+0x128,0x002a68c0 if case=='legacy' else 0x002a69c0);word(CTX+0x12c,20<<16)
    uc.mem_write(CTX+0x120,struct.pack('<IH',0x10005a2e,20))
    uc.mem_write(CTX+0x148,struct.pack('<II',0x2000d000,0x2000c800))
    uc.mem_write(0x20003ff8,struct.pack('<II',9,1));uc.mem_write(0x200023e8,struct.pack('<4I',9,9,0x002a69c0,20<<16))
    uc.mem_write(0x2000d020,b'\xa5'*32);word(0x2000c84c,0x5a5a5a5a)
    word(0x10000008,101);word(0x400061b0,0x10000 if case=='busy' else 0)
    uc.mem_write(SP,struct.pack('<II',10,2))
    writes=[];prime=[];reads=[];low=[SP];callbacks=[]
    callback_addresses={symbols[n] for n in ['tt_metadata_io_read','tt_metadata_io_write','tt_metadata_io_now','tt_metadata_io_barrier']}
    def instruction(machine,address,size,user):
        if address==symbols['tt_metadata_task_start_probe']:
            assert machine.reg_read(UC_ARM_REG_SP)%8==0
            assert bytes(machine.mem_read(machine.reg_read(UC_ARM_REG_SP),8))==struct.pack('<II',10,2)
        if address in callback_addresses:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1 and machine.reg_read(UC_ARM_REG_SP)%8==0
            callbacks.append(address)
        if address==symbols['tt_metadata_task_account_probe'] and case=='setup-account':word(0x400061ac,1)
    def write(machine,access,address,size,value,user):
        if SP-256<=address<SP:low[0]=min(low[0],address);return
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        assert (0x2000d020<=address and address+size<=0x2000d040 or
                0x2000c848<=address and address+size<=0x2000c850 or address==0x400061b0 or
                CTX+0x120<=address and address+size<=CTX+0x126 or
                0x20003ff8<=address and address+size<=0x20004000 or
                0x20003cac<=address and address+size<=0x20003ccc or
                0x10017fd0<=address and address+size<=0x10017fe8)
        if 0x2000c000<=address<0x2000e000 or address==0x400061b0:writes.append((address,size,value))
        if address==0x2000d030 and case=='setup-during':word(0x400061ac,1)
        if address==0x400061b0:
            assert value==0x10000 and size==4;prime.append(address)
    def read(machine,access,address,size,value,user):
        if 0x40006000<=address<0x40007000:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1;reads.append(address)
            if address==0x400061ac and prime:
                word(0x400061b0,0x10000 if case=='wait' else 0)
                word(0x400061b8,0x10000 if case not in ('complete','failed') else 0)
                word(0x400061bc,0x10000 if case=='complete' else 0)
                if case=='setup-after':word(0x400061ac,1)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_MEM_READ,read)
    for reg,value in [(UC_ARM_REG_R0,CTX),(UC_ARM_REG_R1,int(case!='unowned')),
        (UC_ARM_REG_R2,symbols['tt_metadata_fixed_io']),(UC_ARM_REG_R3,CTX),
        (UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1),(UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,value)
    preserved={r:0x12340000+i for i,r in enumerate([UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11])}
    for reg,value in preserved.items():uc.reg_write(reg,value)
    entry=symbols['tt_metadata_task_aligned_entry' if aligned else 'tt_metadata_task_start_probe']
    uc.emu_start(entry|1,END,count=5000)
    assert uc.reg_read(UC_ARM_REG_PC)==END
    assert uc.reg_read(UC_ARM_REG_R0)=={'active':2,'wait':1,'complete':3,'legacy':0}.get(case,4)
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    for reg,value in preserved.items():assert uc.reg_read(reg)==value
    accepted=case in ('active','wait','complete')
    assert bytes(uc.mem_read(CTX+0x120,6))==struct.pack('<IH',0x10005a42 if accepted else 0x10005a2e,0 if accepted else 20)
    assert len(prime)==int(case not in ('setup-during','busy','legacy','unowned'))
    assert len(writes)==(0 if case in ('busy','legacy','unowned') else 10 if case=='setup-during' else 11)
    if writes:
        assert bytes(uc.mem_read(0x2000d020,32))==struct.pack('<8I',1,0x148080,0x10005a2e,*([0x10006000]*4),0)
        assert bytes(uc.mem_read(0x2000c848,8))==struct.pack('<II',0x2000d020,0x5a5a5a1a)
    assert SP-low[0]<=160+(16+alignment if aligned else 0)
    if case=='legacy':assert not callbacks and not reads
