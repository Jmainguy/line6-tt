"""Real ARM decision and stock continuation. No live callback is installed.

Direct enum-to-stock cases intentionally demonstrate why cancellation needs
an adapter. Admission, IRQ publication and physical DMA are not modeled.
"""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_READ, UC_PROT_EXEC
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_IPSR, UC_ARM_REG_BASEPRI, UC_ARM_REG_FAULTMASK
from unicorn.arm_const import UC_ARM_REG_R12
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target

@pytest.fixture(scope='module',params=[False,True,'worker'],ids=['direct','routed','worker'])
def code(tmp_path_factory,request):
    d=tmp_path_factory.mktemp('completion-arm')
    binaries=[]
    for name in ['one','two']:
        obj,elf,binary=[d/(name+s) for s in ['.o','.elf','.bin']]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-fstack-usage','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_completion_arm_probe.c'),
            '-o',str(obj)],check=True)
        objects=[str(obj)]
        if request.param:
            route=d/(name+'-route.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-c',str(ROOT/'tests/metadata_completion_route.S'),'-o',str(route)],check=True)
            objects.append(str(route))
            patch=d/(name+'-patch.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-c',str(ROOT/'tests/metadata_completion_patch.S'),'-o',str(patch)],check=True)
            objects.append(str(patch))
            init=d/(name+'-init.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
                '-fstack-usage','-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_cancel_init_arm_probe.c'),
                '-o',str(init)],check=True)
            init_entry=d/(name+'-init-entry.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-c',str(ROOT/'tests/metadata_cancel_init_entry.S'),'-o',str(init_entry)],check=True)
            objects.extend([str(init),str(init_entry)])
            if request.param=='worker':
                flush=d/(name+'-flush.o')
                subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                    '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
                    '-fstack-usage','-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests/reader_flush_arm_probe.c'),
                    '-o',str(flush)],check=True)
                objects.append(str(flush))
                for source,suffix in [('reader_flush_entry.S','-flush-entry.o'),
                                      ('metadata_cancel_flush_worker.S','-worker.o')]:
                    obj_asm=d/(name+suffix)
                    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                        '-c',str(ROOT/'tests'/source),'-o',str(obj_asm)],check=True)
                    objects.append(str(obj_asm))
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-completion-probe.ld'),
            *objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        frames=(d/(name+'.su')).read_text().splitlines()
        assert len(frames)==1 and frames[0].endswith('\t20\tstatic')
        sections={0x1402e300:'.completion_decision'}
        if request.param:
            sections.update({0x10012f1c:'.completion_patch',0x10017fe8:'.completion_veneer',
                             0x1402e600:'.completion_route',0x1402e700:'.cancel_init',
                             0x1402ea00:'.cancel_init_entry'})
        if request.param=='worker':
            sections.update({0x1402e000:'.cancel_flush',0x1402eb00:'.cancel_flush_worker',
                             0x2000d694:'.flush_state'})
        chunks={}
        for address,section in sections.items():
            output=d/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section',section+'='+str(output),str(elf)],check=True)
            chunks[address]=output.read_bytes()
        binaries.append(chunks)
    assert binaries[0]==binaries[1]
    if request.param:
        patch=binaries[0][0x10012f1c];veneer=binaries[0][0x10017fe8]
        assert len(patch)==4 and len(veneer)==8
        assert stock_bytes()(0x10012f1c,4)==bytes.fromhex('03212046')
        assert branch_target(0x10012f1c,*struct.unpack('<HH',patch),include_tail=True)==0x10017fe8
        assert veneer==bytes.fromhex('dff800f0')+struct.pack('<I',0x1402e601)
    print('completion section sizes:',{hex(a):len(b) for a,b in binaries[0].items()})
    return binaries[0],request.param

@pytest.mark.parametrize('case',['valid','stale','pending','unbound','armed','wrong_owner','unaccounted','legacy','wrong_task','handler','basepri','faultmask','status_missing','status_owner','status_error','status_short'])
@pytest.mark.parametrize('observer',[0,1,2])
@pytest.mark.parametrize('skew',[0,4])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('hardware',['idle','busy','epoch_change','timeout','event_replaced'])
def test_real_decision_at_stock_phase3_boundary(code,case,observer,skew,mask,hardware,shared_validator=False):
    code,routed=code
    worker=routed=='worker'
    if not worker and hardware!='idle':pytest.skip('controller scenarios require worker')
    # Stock USB stack is 10004b6c..10004e6c; its task prologue uses 64 bytes.
    # skew=4 is its real post-prologue SP; skew=0 checks the alternate alignment.
    raw=stock_bytes();ctx=0x100059c4;sp=0x10004e30;entry=0x1402e300
    sp-=skew
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in [(0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402e000,0x2000),(0x40006000,0x1000)]:uc.mem_map(a,n)
    uc.mem_write(0x10012ef2,raw(0x10012ef2,0x72))
    uc.mem_write(0x100127c8,raw(0x100127c8,0x38))
    uc.mem_write(0x10012656,raw(0x10012656,0x4a))
    assert raw(0x10012800,8)==bytes.fromhex('2de9f04f002387b0')
    for address,data in code.items():uc.mem_write(address,data)
    uc.mem_protect(0x1402e000,0x2000,UC_PROT_READ|UC_PROT_EXEC)
    # Exact stock replacement; adjacent call/return handling remains original.
    if routed:
        expected=bytearray(raw(0x10012ef2,0x72))
        expected[0x2a:0x2e]=code[0x10012f1c]
        assert bytes(uc.mem_read(0x10012ef2,0x72))==bytes(expected)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(0x10007744,4 if case=='wrong_task' else 3);put(0x10004b5c,3)
    put(0x10000008,101)
    put(ctx+0x128,0x002a68c0 if case=='legacy' else 0x002a69c0,20<<16)
    put(ctx+0x120,0x10005a2e if case=='unaccounted' else 0x10005a42)
    put(ctx+0x150,0x10006000);put(0x10006034,0x10001041 if routed and case=='legacy' else entry|1)
    put(0x20003ff8,9,0);put(0x200023e8,10 if case=='stale' else 9,9,0x002a69c0,20<<16)
    put(0x20003cac,0,0,0,1,9,2 if case=='armed' else 3,1,0)
    put(0x2000384c+96,1,9,3,1,0,0,0)
    put(0x20003ccc,0,0 if case=='unbound' else 1)
    put(0x10017fd0,2 if case=='wrong_owner' else 1,9,101,10,1,observer)
    put(0x2000d480,0 if case=='status_missing' else 2 if case=='status_owner' else 1,
        9,0x8080 if case=='status_error' else 0x18000 if case=='status_short' else 0x8000)
    put(0x400061ac,int(case=='pending'))
    result=[];primes=[];cancel=[];legacy=[];handoff=[];attempt_writes=[];flush_writes=[];sleeps=[];steps=[]
    initialized=routed and mask==0 and case in ('stale','pending','unaccounted','status_missing','status_owner','status_error','status_short')
    low_sp=[sp];stack_writes=[];route_r12=[]
    sub_before=bytes(uc.mem_read(0x20003cac,32))
    events_before=bytes(uc.mem_read(0x2000384c,124))
    def hook(m,a,n,u):
        low_sp[0]=min(low_sp[0],m.reg_read(UC_ARM_REG_SP))
        if routed and a==0x10012f1c:
            route_r12.append(m.reg_read(UC_ARM_REG_R12))
        if routed and a==entry:
            assert m.reg_read(UC_ARM_REG_SP)%8==0
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        elif a==0x1402ea00:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==mask
            assert m.reg_read(UC_ARM_REG_R0)==ctx and m.reg_read(UC_ARM_REG_R1)==2
            assert m.reg_read(UC_ARM_REG_R2)==1 and m.reg_read(UC_ARM_REG_R3)==9
            handoff.append(a)
        elif a==0x1402e700:
            assert m.reg_read(UC_ARM_REG_SP)%8==0
        elif a==0x10001020:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==mask
            assert m.reg_read(UC_ARM_REG_R0)==((1 if initialized and hardware in ('idle','event_replaced') else 2) if worker else int(initialized))
            assert m.reg_read(UC_ARM_REG_R2)==1 and m.reg_read(UC_ARM_REG_R3)==9
            if worker:assert m.reg_read(UC_ARM_REG_R1)==ctx
            cancel.append(a);m.emu_stop() # flush execution/retirement next stage absent
        elif a==0x1402e000:
            steps.append(a)
            assert len(steps)<=5
        elif a==0x100168ac:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==0 and m.reg_read(UC_ARM_REG_R0)==1
            sleeps.append(a)
            if hardware!='busy':put(0x400061b4,0)
            if hardware=='epoch_change':put(0x200023e8,11)
            if hardware=='timeout':put(0x10000008,111)
            if hardware=='event_replaced':put(0x2000384c+96,2,10,3)
            # Model permitted caller-clobbered registers at a C/RTOS return.
            m.reg_write(UC_ARM_REG_R2,0xabababab);m.reg_write(UC_ARM_REG_R3,0xcdcdcdcd)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==0x10001040:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==mask
            assert m.reg_read(UC_ARM_REG_R0)==ctx and m.reg_read(UC_ARM_REG_R1)==3
            legacy.append(a);m.reg_write(UC_ARM_REG_R0,0)
            m.reg_write(UC_ARM_REG_R12,0x13579bdf)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
        elif a==0x10012f22:
            result.append(m.reg_read(UC_ARM_REG_R0))
            if routed:
                assert m.reg_read(UC_ARM_REG_R12)==(0x13579bdf if case=='legacy' else route_r12[0])
        elif a==0x10011fd8:
            primes.append(a);m.reg_write(UC_ARM_REG_R0,0);m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,hook)
    def write(m,access,address,size,value,user):
        if 0x10004b6c<=address and address+size<=0x10004e6c:
            stack_writes.append((address,size))
        elif 0x2000d694<=address and address+size<=0x2000d6b8:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            attempt_writes.append((address,size))
        elif address==0x400061b4:
            assert worker and initialized and size==4 and value==0x10000
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            flush_writes.append(value)
        else:
            # Only stock IN fallback's CPU-owned cursor/count can be written.
            assert ctx+0x120<=address and address+size<=ctx+0x126
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_R4,ctx);uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.reg_write(UC_ARM_REG_R12,0x2468ace0)
    if case=='handler':uc.reg_write(UC_ARM_REG_IPSR,16)
    if case=='basepri':uc.reg_write(UC_ARM_REG_BASEPRI,32)
    if case=='faultmask':uc.reg_write(UC_ARM_REG_FAULTMASK,1)
    uc.emu_start(0x10012ef3,0x10012f64,count=10000)
    cancelled=routed and case not in ('valid','legacy')
    assert uc.reg_read(UC_ARM_REG_PC)==(0x10001020 if cancelled else 0x10012f64)
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    accepted=case=='valid' and (routed or mask==1)
    returned=1 if accepted else 0 if case=='legacy' and (routed or mask==1) else 2
    assert result==([] if cancelled else [returned])
    # A real adapter must divert CANCEL before this stock fallback. These
    # negative tests keep that integration hazard visible, not authorized.
    assert len(primes)==int(case=='legacy' or (not routed and not accepted))
    assert len(cancel)==int(cancelled)
    assert len(handoff)==int(cancelled)
    assert len(legacy)==int(routed and case=='legacy')
    assert bytes(uc.mem_read(0x20003cac,32))==sub_before
    if worker and initialized and hardware=='event_replaced':
        changed=bytearray(events_before);changed[96:108]=struct.pack('<3I',2,10,3)
        assert bytes(uc.mem_read(0x2000384c,124))==bytes(changed)
    else:assert bytes(uc.mem_read(0x2000384c,124))==events_before
    deep_init=routed and mask==0 and case in ('stale','pending','unbound','armed','wrong_owner','unaccounted','status_missing','status_owner','status_error','status_short')
    if worker and initialized:
        assert sp-low_sp[0]<=160+skew # includes modeled sleep, not real RTOS subtree
    elif shared_validator:assert sp-low_sp[0]<=88+skew
    else:assert sp-low_sp[0]==(72+skew if deep_init else 60+skew if routed else 32)
    assert stack_writes and min(a for a,n in stack_writes)==low_sp[0]
    assert low_sp[0]>=0x10004b6c
    attempt=struct.unpack('<9I',uc.mem_read(0x2000d694,36))
    assert bool(attempt_writes)==initialized
    if worker and initialized:
        assert attempt[0:3]==(10 if case=='stale' else 9,101,10)
        assert attempt[3]==(0 if hardware=='busy' else 2 if hardware in ('idle','event_replaced') else 3)
        assert attempt[4:]==(1,1,1 if hardware in ('idle','event_replaced') else 2,1,9)
        assert flush_writes==[0x10000]
        assert len(steps)==(5 if hardware=='busy' else 2)
        assert len(sleeps)==(4 if hardware=='busy' else 1)
    else:
        assert attempt==((10 if case=='stale' else 9,101,10,4,0,1,0,1,9) if initialized else (0,)*9)
        assert not flush_writes and not steps and not sleeps
