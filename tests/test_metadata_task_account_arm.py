import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_PRIMASK
ROOT=Path(__file__).resolve().parents[1]
ENTRY,END,CTX,SP=0x1402da00,0x10001000,0x100059c4,0x10007000

@pytest.fixture(scope='module',params=['isolated','combined'])
def account(tmp_path_factory,request):
    if request.param=='combined':
        sys.path.insert(0,str(ROOT/'tests'))
        from test_reader_cancel_combined import combined
        base=combined('--with-spifi-metadata-transmit')
        one=combined('--with-spifi-metadata-task-account')
        two=combined('--with-spifi-metadata-task-account')
        assert {p.name for p in one.glob('*.bin')}=={p.name for p in base.glob('*.bin')} | {'metadata-task-account.bin'}
        for p in base.glob('*.bin'):
            assert p.read_bytes()==(one/p.name).read_bytes(),p.name
        for p in one.glob('*.bin'):
            assert p.read_bytes()==(two/p.name).read_bytes(),p.name
        code=(one/'metadata-task-account.bin').read_bytes()
        assert len(code)==336
        elf=one/'ahb-state.elf'
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        symbols={line.split()[2]:int(line.split()[0],16) for line in
            subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(line.split())==3}
        for name,address in {'tt_metadata_task_account_probe':ENTRY,
            'tt_metadata_publication':0x20003ff8,'tt_metadata_epoch':0x200023e8,
            'tt_metadata_capture':0x200023ec,'tt_probe_submissions':0x20003cac,
            'tt_metadata_observer_state':0x10017fd0}.items():
            assert symbols[name]==address
        assert (one/'metadata_task_account.su').read_text().rstrip().endswith('\t20\tstatic')
        return code
    directory=tmp_path_factory.mktemp('account-arm');builds=[]
    for name in ['one','two']:
        obj,elf,binary=(directory/(name+s) for s in ['.o','.elf','.bin'])
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access','-fstack-usage',
            '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_task_account_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-task-account-probe.ld'),str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary',str(elf),str(binary)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        builds.append((binary.read_bytes(),(directory/(name+'.su')).read_text()))
    assert builds[0]==builds[1]
    assert len(builds[0][0])==336
    assert builds[0][1].rstrip().endswith('\t20\tstatic')
    print('account bytes:',len(builds[0][0]),'frames:',builds[0][1])
    return builds[0][0]

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('result',[-2,-1,0,1,2,3])
@pytest.mark.parametrize('case',['valid','legacy','bad-context','pending','stale','replay','bad-owner'])
def test_actual_fields(account,mask,result,case):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x1402d000,0x1000);uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x20002000,0x2000);uc.mem_map(0x40006000,0x1000)
    uc.mem_write(ENTRY,account)
    setup0=0x002a68c0 if case=='legacy' else 0x002a69c0
    uc.mem_write(CTX+0x128,struct.pack('<II',setup0,20<<16))
    fields=struct.pack('<IH',0x10005a42 if case=='replay' else 0x10005a2e,0 if case=='replay' else 20)
    uc.mem_write(CTX+0x120,fields+b'\xa5\xa5')
    uc.mem_write(0x20003ff8,struct.pack('<II',9,0))
    uc.mem_write(0x200023e8,struct.pack('<4I',10 if case=='stale' else 9,9,0x002a69c0,20<<16))
    sub=struct.pack('<8I',0,0,0,1,9,2,1,0);uc.mem_write(0x20003cac,sub)
    uc.mem_write(0x10017fd0,struct.pack('<6I',2 if case=='bad-owner' else 1,9,101,10,1,result&0xffffffff))
    uc.mem_write(0x400061ac,struct.pack('<I',int(case=='pending')))
    writes=[];reads=[]
    def write(machine,access,address,size,value,user):
        assert SP-128<=address and address+size<=SP or CTX+0x120<=address and address+size<=CTX+0x126
        if CTX+0x120<=address<CTX+0x126:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1;writes.append((address,size))
    def read(machine,access,address,size,value,user):
        if address==0x400061ac:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1;reads.append(address)
    uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_MEM_READ,read)
    for reg,value in [(UC_ARM_REG_R0,CTX+1 if case=='bad-context' else CTX),
        (UC_ARM_REG_R1,result&0xffffffff),(UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1),
        (UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,value)
    uc.emu_start(ENTRY|1,END,count=1000)
    accepted=case=='valid' and 0<=result<=2
    want=0 if case=='legacy' else result+1 if accepted else 4
    assert uc.reg_read(UC_ARM_REG_PC)==END and uc.reg_read(UC_ARM_REG_R0)==want
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert len(reads)==int(case!='bad-context')
    # Both CPU-owned fields are under the same mask; C may reorder stores.
    assert sorted(writes)==([(CTX+0x120,4),(CTX+0x124,2)] if accepted else [])
    assert bytes(uc.mem_read(CTX+0x120,8))==(struct.pack('<IH',0x10005a42,0) if accepted else fields)+b'\xa5\xa5'
    assert bytes(uc.mem_read(0x20003cac,32))==sub
