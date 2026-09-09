"""Joined TX/accounting execution; I/O callbacks remain hardware fixtures."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE,UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_PRIMASK,UC_ARM_REG_IPSR,UC_ARM_REG_CONTROL,UC_ARM_REG_BASEPRI,UC_ARM_REG_FAULTMASK
ROOT=Path(__file__).resolve().parents[1]
ENTRY,END,CTX,SP=0x1402dc00,0x10001000,0x100059c4,0x10007000
IO,COOKIE=0x10006000,0x1234
READ,WRITE,CLOCK,BARRIER=0x10001100,0x10001110,0x10001120,0x10001130

@pytest.fixture(scope='module')
def joined(tmp_path_factory):
    directory=tmp_path_factory.mktemp('joined');builds=[]
    for variant in ['one','two']:
        out=directory/variant;out.mkdir();objects=[];frames={}
        for name,source in [('metadata_transmit','metadata_transmit_arm_probe'),
            ('metadata_task_account','metadata_task_account_arm_probe'),('metadata_task_start','metadata_task_start_probe')]:
            obj=out/(name+'.o');objects.append(str(obj))
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
                '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access','-fstack-usage',
                '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests'/(source+'.c')),'-o',str(obj)],check=True)
            frames.update({line.split('\t')[0].split(':')[-1]:int(line.split('\t')[1])
                for line in (out/(name+'.su')).read_text().splitlines()})
        elf=out/'joined.elf'
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-task-start-probe.ld'),*objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        sections=[]
        for name,address in [('transmit',0x1402d400),('task_account',0x1402da00),('task_start',ENTRY)]:
            binary=out/(name+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section',f'.{name}={binary}',str(elf)],check=True)
            sections.append((address,binary.read_bytes()))
        builds.append((sections,frames))
    assert builds[0]==builds[1]
    assert [len(data) for _,data in sections]==[1184,336,220]
    assert frames['tt_metadata_task_start_probe']==48
    print('joined sizes:',[(hex(a),len(b)) for a,b in sections],'frames:',frames)
    return builds[0]

@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('case',['active','wait','complete','cancel','late-account','changed-account','unowned','legacy','malformed','replay','write-fail'])
def test_joined_guard(joined,mask,case):
    sections,frames=joined
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x1402d000,0x3000);uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x20002000,0x2000);uc.mem_map(0x40006000,0x1000)
    for address,data in sections:uc.mem_write(address,data)
    uc.mem_write(0x10007744,struct.pack('<I',3));uc.mem_write(0x10004b5c,struct.pack('<I',3))
    setup=0x002a68c0 if case=='legacy' else 0x002a6940 if case=='malformed' else 0x002a69c0
    uc.mem_write(CTX+0x128,struct.pack('<II',setup,20<<16))
    original=struct.pack('<IH',0x10005a42 if case=='replay' else 0x10005a2e,0 if case=='replay' else 20)
    uc.mem_write(CTX+0x120,original+b'\xa5\xa5')
    uc.mem_write(0x20003ff8,struct.pack('<II',9,1))
    uc.mem_write(0x200023e8,struct.pack('<4I',9,9,0x002a69c0,20<<16))
    uc.mem_write(IO,struct.pack('<4I',READ|1,WRITE|1,CLOCK|1,BARRIER|1))
    uc.mem_write(SP,struct.pack('<II',10,2))
    calls=[];writes=[];barriers=[];low=[SP];account_calls=[]
    def instruction(machine,address,size,user):
        if address==0x1402da00:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            account_calls.append(address)
            if case=='late-account':machine.mem_write(0x400061ac,struct.pack('<I',1))
            if case=='changed-account':machine.mem_write(CTX+0x128,struct.pack('<I',0x002a68c0))
        if address not in (READ,WRITE,CLOCK,BARRIER):return
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        assert machine.reg_read(UC_ARM_REG_SP)%8==0
        assert machine.reg_read(UC_ARM_REG_R0)==COOKIE
        target=machine.reg_read(UC_ARM_REG_R1);value=0;primed=len(writes)==11
        calls.append(address)
        if address==READ:
            if target==0x400061ac:value=int(case=='cancel' and primed)
            elif target==0x400061b0:value=0x10000 if primed and case=='wait' else 0
            elif target==0x400061b8:value=0x10000 if primed and case!='complete' else 0
            elif target==0x400061b4:value=0
            elif target==0x400061bc:value=0x10000 if primed and case=='complete' else 0
            elif target==0x10005b0c:value=0x2000d000
            elif target==0x10005b10:value=0x2000c800
            elif target==0x2000c84c:value=0x5a5a5a5a
            else:assert False,hex(target)
        elif address==WRITE:
            writes.append((target,machine.reg_read(UC_ARM_REG_R2)))
            if target==0x400061b0:assert len(writes)==11 and len(barriers)==1
            value=int(not(case=='write-fail' and len(writes)==4))
        elif address==CLOCK:value=101
        else:barriers.append(address)
        machine.reg_write(UC_ARM_REG_R0,value);machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def memory_write(machine,access,address,size,value,user):
        assert (SP-256<=address and address+size<=SP or
            CTX+0x120<=address and address+size<=CTX+0x126 or
            0x20003ff8<=address and address+size<=0x20004000 or
            0x20003cac<=address and address+size<=0x20003ccc or
            0x10017fd0<=address and address+size<=0x10017fe8)
        if SP-256<=address<SP:low[0]=min(low[0],address)
        else:assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,memory_write)
    for reg,value in [(UC_ARM_REG_R0,CTX),(UC_ARM_REG_R1,int(case!='unowned')),
        (UC_ARM_REG_R2,IO),(UC_ARM_REG_R3,COOKIE),(UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1),
        (UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,value)
    uc.emu_start(ENTRY|1,END,count=5000)
    want={'active':2,'wait':1,'complete':3,'legacy':0}.get(case,4)
    assert uc.reg_read(UC_ARM_REG_PC)==END and uc.reg_read(UC_ARM_REG_R0)==want
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    accepted=case in ('active','wait','complete')
    assert bytes(uc.mem_read(CTX+0x120,8))==(struct.pack('<IH',0x10005a42,0) if accepted else original)+b'\xa5\xa5'
    if case in ('legacy','malformed','replay'):assert not calls and not account_calls
    else:assert len(account_calls)==1
    assert len(writes)==(0 if case in ('unowned','legacy','malformed','replay') else 4 if case=='write-fail' else 11)
    assert sum(a==0x400061b0 for a,_ in writes)<=1
    assert SP-low[0]<=frames['tt_metadata_task_start_probe']+max(
        frames['tt_metadata_transmit_probe']+frames['tt_submission_valid'],frames['tt_metadata_task_account_probe'])


@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('fault',['handler','unprivileged','basepri','faultmask','other-task','out-of-range','uninitialized-id'])
def test_execution_admission(joined,mask,fault):
    sections,_=joined;uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x1402d000,0x3000);uc.mem_map(0x10000000,0x20000)
    for address,data in sections:uc.mem_write(address,data)
    current=16 if fault=='out-of-range' else 0xffffffff if fault=='uninitialized-id' else 3
    usb=4 if fault=='other-task' else current
    uc.mem_write(0x10007744,struct.pack('<I',current));uc.mem_write(0x10004b5c,struct.pack('<I',usb))
    touched=[]
    def access(machine,kind,address,size,value,user):
        if 0x1402d000<=address<0x14030000 or SP-128<=address<SP+8:return
        assert kind==16 and address in (0x10007744,0x10004b5c)
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        touched.append(address)
    uc.hook_add(UC_HOOK_MEM_READ,access);uc.hook_add(UC_HOOK_MEM_WRITE,access)
    for reg,value in [(UC_ARM_REG_R0,CTX),(UC_ARM_REG_R1,1),(UC_ARM_REG_R2,0),
        (UC_ARM_REG_R3,0),(UC_ARM_REG_SP,SP),(UC_ARM_REG_LR,END|1),(UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,value)
    special={'handler':(UC_ARM_REG_IPSR,16),'unprivileged':(UC_ARM_REG_CONTROL,1),
        'basepri':(UC_ARM_REG_BASEPRI,32),'faultmask':(UC_ARM_REG_FAULTMASK,1)}
    if fault in special:uc.reg_write(*special[fault])
    initial_mask_view=uc.reg_read(UC_ARM_REG_PRIMASK)
    def instruction(machine,address,size,user):
        if fault in special:
            # Early processor-mode rejection must not execute CPSID/MSR.
            assert address not in (ENTRY+0x32,ENTRY+0xb2)
    uc.hook_add(UC_HOOK_CODE,instruction)
    uc.emu_start(ENTRY|1,END,count=300)
    assert uc.reg_read(UC_ARM_REG_PC)==END and uc.reg_read(UC_ARM_REG_R0)==4
    # Unicorn exposes a zero mask view after entering unprivileged mode.
    # Compare that pre-execution view and separately forbid mask instructions;
    # do not claim the debugger view proves a hidden hardware mask value.
    assert uc.reg_read(UC_ARM_REG_SP)==SP and uc.reg_read(UC_ARM_REG_PRIMASK)==initial_mask_view
    assert touched==([] if fault in special else [0x10007744,0x10004b5c])
