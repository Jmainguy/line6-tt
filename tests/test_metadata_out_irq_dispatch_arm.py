"""Stock route, actual dispatcher/attribution; fixture-owned producer exclusion."""
import struct,subprocess,sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes
from test_metadata_stock_owner_gate import gate
@pytest.fixture(scope='module',params=[(False,False),(True,False),(True,True),(True,'outlined'),(True,'shared'),(True,'shared-flush'),(True,'shared-controller')])
def dispatch(tmp_path_factory,request):
    real_wake,compact=request.param
    shared_flush=compact in ('shared-flush','shared-controller')
    shared_validator=compact=='shared' or shared_flush
    folder=tmp_path_factory.mktemp('out-irq-dispatch');builds=[]
    for name in ('a','b'):
        objects=[]
        sources=['metadata_out_irq_route.S','metadata_out_irq_dispatch_arm.c','metadata_out_attribution_arm.c','metadata_fault_drain_arm.c','metadata_fault_retire_arm.c']
        if real_wake:sources.append('reader_event_pump_arm_probe.c')
        if shared_validator:sources.append('metadata_shared_submission.c')
        if shared_flush:sources.append('metadata_shared_flush.c')
        if compact=='shared-controller':sources.append('metadata_shared_controller.c')
        for source in sources:
            obj=folder/(name+source+'.o');objects.append(str(obj))
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
                *(['-mllvm','-enable-machine-outliner=always'] if compact=='outlined' else []),
                *(['-DTT_SHARED_SUBMISSION_VALID=1'] if shared_validator else []),
                *(['-DTT_SHARED_FLUSH_STEP=1'] if shared_flush else []),
                *(['-DTT_SHARED_CONTROLLER_IDLE=1'] if compact=='shared-controller' else []),
                '-ffreestanding','-fno-builtin','-mno-unaligned-access','-Wall','-Wextra','-Werror',
                '-ffunction-sections','-fdata-sections','-fstack-usage','-I',str(ROOT/'firmware'),
                '-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
        usage=(folder/(name+'metadata_out_irq_dispatch_arm.c.su')).read_text().splitlines()
        frames={line.split('\t')[0].rsplit(':',1)[1]:int(line.split('\t')[1]) for line in usage}
        assert all(line.endswith('\tstatic') for line in usage)
        assert frames['tt_out_fault_task_service']==(240 if compact=='shared-controller' else 232 if shared_flush else 216)
        assert frames['__aeabi_memcpy4']==0
        elf=folder/(name+'.elf')
        retain=[] if compact else ['--undefined=tt_metadata_fault_drain_probe']
        subprocess.run(['ld.lld','--fatal-warnings','--gc-sections',*retain,'-T',str(ROOT/'tests/metadata-out-irq-dispatch.ld'),*objects,'-o',str(elf)],check=True)
        chunks={}
        sections=[('out_irq_patch',0x100120d4),('out_irq_veneer',0x10001040),
                          ('out_irq_route',0x1402d100),('out_dispatch',0x1402d200),('out_attribution',0x1402e400),('fault_drain',0x1402e800),('fault_retire',0x1402f300),('fault_turn',0x1402ff80)]
        if real_wake:sections.append(('wake_adapter',0x1402e000))
        if shared_validator:sections.append(('shared_submission',0x1402e800))
        if shared_flush:sections.append(('shared_flush',0x1402e880))
        if compact=='shared-controller':sections.append(('shared_controller',0x1402ea00))
        if compact:sections=[(s,a) for s,a in sections if s!='fault_drain']
        for section,a in sections:
            binary=folder/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[a]=binary.read_bytes()
        symbols={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(p:=line.split())==3}
        assert ('tt_metadata_fault_drain_probe' not in symbols)==bool(compact)
        if compact:
            total=sum(len(data) for address,data in chunks.items() if 0x1402d100<=address<0x14030000)
            # Machine outlining currently produces no code-size reduction.
            if compact=='shared-controller':
                assert total==4450
            elif compact=='shared-flush':
                assert total==4446
                assert symbols['tt_submission_valid']==0x1402e800
                assert symbols['tt_flush_step']==0x1402e880
            elif compact=='shared':
                # Only one validator existed in the recovery-only build;
                # cross-lifecycle sharing is not credited by this measurement.
                assert total==4354
                assert symbols['tt_submission_valid']==0x1402e800
            else:assert total==4342
        builds.append((chunks,symbols['tt_probe_event_signal_internal']&~1,symbols['tt_out_irq_attribution']&~1,symbols['tt_out_irq_contain']&~1,symbols['tt_out_fault_task_service']&~1))
    assert builds[0]==builds[1];return (*builds[0],real_wake)
@pytest.mark.parametrize('fault',[None,'legacy','proof','writer','orphan','full','wake','error',
    'qh_base','observer','timeout','owner'])
@pytest.mark.parametrize('mask',[0,1])
def test_dispatch(dispatch,fault,mask):
    dispatch,wake_address,attribution_address,contain_address,service_address,real_wake=dispatch
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x1402d000,0x3000),(0x20000000,0x4000),
                (0x2000d000,0x1000),(0x40006000,0x1000)):uc.mem_map(a,n)
    uc.mem_write(0x100120b8,raw(0x100120b8,0x76));uc.mem_write(0x10012300,raw(0x10012300,8))
    for a,b in dispatch.items():uc.mem_write(a,b)
    if real_wake:
        uc.mem_map(0xe000e000,0x1000)
        for a,n in ((0x100165ce,0x56),(0x1001640e,0x16),(0x10016828,12),(0x10009274,20)):
            uc.mem_write(a,raw(a,n))
    controller,table=struct.unpack('<II',raw(0x10012300,8))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    if real_wake:
        put(0x10000060,0x10007749 if fault=='wake' else 0x10007748)
        put(0x10007748+8,0);put(0x10007748+40,0);put(0x10004b60,0,1)
    put(table+0x40,0x10001101,0);put(table+0xb0,0x100059c4)
    put(0x100059c4+0x148,0 if fault=='proof' else 0x2000d000,
        0 if fault=='qh_base' else 0x2000c800)
    put(controller+0x1bc,1);put(0x2000d004,0x8040 if fault=='error' else 0x8000)
    if fault!='legacy':
        put(0x2000d48c,0 if fault=='orphan' else 4,9)
        put(0x20003cac,2,9,2,1,9,3,2,0);put(0x2000d4d4,2,9)
        put(0x2000d4dc,2,9,100,10,3,1)
        if fault=='observer':put(0x2000d4dc,3)
        if fault=='timeout':put(0x2000d4dc+12,0)
        if fault=='owner':put(0x20003cac,3)
    put(0x2000d4cc,int(fault=='writer'))
    if fault=='full':put(0x2000384c+108,8,0,8,0)
    trace=[];pending=[]
    deferred=False
    def code(m,a,n,u):
        while pending:
            address,value=pending.pop();put(address,value)
        if real_wake and a==wake_address:
            trace.append(0x100010a0)
        if a==attribution_address:
            trace.append(0x10001080)
            assert m.reg_read(UC_ARM_REG_R0)==2 and m.reg_read(UC_ARM_REG_R1)==9
        if a==contain_address:trace.append(0x10001060)
        if a==0x10001100 or (not real_wake and a==wake_address):
            trace.append(a)
            result=int(fault!='wake')
            m.reg_write(UC_ARM_REG_R0,result);m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,u):
        if a==controller+0x1b4:
            assert v in ((1,0x10000) if deferred else (1,));trace.append(('task-flush',v) if deferred else 'flush')
        if a==controller+0x1bc:
            assert v==1;trace.append('ack');pending.append((a,0))
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_SP,0x10007000);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.emu_start(0x100120b9,0x1001212e,count=5000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1001212e and uc.reg_read(UC_ARM_REG_SP)==0x10007000
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    if fault=='legacy':assert trace==[0x10001100,'ack']
    elif fault=='orphan':assert trace==[0x10001060,'flush','ack',0x100010a0]
    elif fault=='writer':assert trace==[0x10001080,0x10001060,0x100010a0]
    elif fault in ('proof','qh_base','observer','timeout','owner'):assert trace==[0x10001080,0x10001060,'flush','ack',0x100010a0]
    elif fault=='full':assert trace==[0x10001080,0x100010a0,0x10001060,'flush','ack',0x100010a0]
    else:
        assert trace==[0x10001080,'ack',0x100010a0]+([0x10001060,'flush',0x100010a0] if fault=='wake' else [])
        assert bytes(uc.mem_read(0x2000d4f4,12))==struct.pack('<III',2,9,0x8040 if fault=='error' else 0x8000)
        assert bytes(uc.mem_read(0x20003ccc,4))==struct.pack('<I',1)
    if real_wake:
        expected_latch=int(fault not in ('legacy','wake'))
        assert bytes(uc.mem_read(0x10004b60,4))==struct.pack('<I',expected_latch)
    if fault not in (None,'legacy','error'):
        assert bytes(uc.mem_read(0x2000d48c,4))==struct.pack('<I',3)
        assert bytes(uc.mem_read(0x2000d500,4))==struct.pack('<I',1)
        assert bytes(uc.mem_read(0x2000d508,8))==struct.pack('<II',int(fault!='writer'),1)
        evidence=bytes(uc.mem_read(0x2000d500,28))
        trace.clear();put(controller+0x1bc,1)
        uc.emu_start(0x100120b9,0x1001212e,count=5000)
        assert uc.reg_read(UC_ARM_REG_PC)==0x1001212e
        assert uc.reg_read(UC_ARM_REG_SP)==0x10007000 and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
        assert trace==([0x10001060] if fault=='writer' else [0x10001060,'ack'])
        assert bytes(uc.mem_read(0x2000d500,28))==evidence

        if fault=='writer':
            assert bytes(uc.mem_read(controller+0x1bc,4))==struct.pack('<I',1)
            # Model the tracked writer returning; do not claim real scheduling.
            put(0x2000d4cc,0);trace.clear()
            uc.emu_start(0x100120b9,0x1001212e,count=5000)
            assert uc.reg_read(UC_ARM_REG_PC)==0x1001212e
            assert trace==[0x10001060,'flush','ack']
            expected=bytearray(evidence);struct.pack_into('<I',expected,8,1)
            assert bytes(uc.mem_read(0x2000d500,28))==expected
            assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    if fault in ('full','wake') and len(dispatch.get(0x1402e800,b''))==876:
        # Keep the exact containment/submission/event records from the IRQ.
        # Model scheduling the USB task; wake failure does NOT prove that this
        # scheduling would occur in production.
        deferred=True;trace.clear()
        put(0x10007744,3);put(0x10004b5c,3);put(0x200023e8,9);put(0x10000008,100)
        before_sub=bytes(uc.mem_read(0x20003cac,32))
        before_events=bytes(uc.mem_read(0x2000384c,124))
        def task(action):
            for r,v in ((UC_ARM_REG_R0,0x100059c4),(UC_ARM_REG_R1,action),(UC_ARM_REG_R2,9),
                (UC_ARM_REG_SP,0x10004e20),(UC_ARM_REG_LR,0x10001201),(UC_ARM_REG_PRIMASK,0)):
                uc.reg_write(r,v)
            uc.emu_start(0x1402e801,0x10001200,count=5000)
            assert uc.reg_read(UC_ARM_REG_PC)==0x10001200
            assert uc.reg_read(UC_ARM_REG_SP)==0x10004e20 and uc.reg_read(UC_ARM_REG_PRIMASK)==0
            return uc.reg_read(UC_ARM_REG_R0)
        assert task(0)==1 and not trace
        assert task(0)==0 and not trace
        # Controller completes the IRQ's OUT flush before this observation.
        put(controller+0x1b4,0)
        assert task(1)==0 and trace==[('task-flush',0x10000)]
        put(controller+0x1b4,0)
        assert task(1)==1 and trace==[('task-flush',0x10000)]
        assert bytes(uc.mem_read(0x20003cac,32))==before_sub
        assert bytes(uc.mem_read(0x2000384c,124))==before_events
        assert bytes(uc.mem_read(0x2000d500,28))==evidence

@pytest.mark.parametrize('entry,epilogue',[(0x10011f58,0x10011fa8),(0x10011fd8,0x1001201e)])
@pytest.mark.parametrize('service_fault',[None,'task','mask','epoch','timeout','exclusion','binding','setup','in_pending'])
@pytest.mark.parametrize('automatic',[False,True])
def test_admitted_writer_full_irq_return(dispatch,gate,entry,epilogue,service_fault,automatic):
    """Real admission/IRQ/epilogue, modeled preemption and deferred service.

    Descriptor work between wrapper admission and return is not executed.
    USBSTS and ENDPTCOMPLETE have independent modeled W1C semantics.
    """
    chunks,wake,attribution,contain,service,real_wake=dispatch
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x1402d000,0x3000),(0x20000000,0x4000),
                (0x2000d000,0x1000),(0x40006000,0x1000),(0xe000e000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x10012028,raw(0x10012028,0x580))
    uc.mem_write(entry,raw(entry,6))
    for source in (chunks,gate):
        for a,data in source.items():uc.mem_write(a,data)
    for a,n in ((0x100165ce,0x56),(0x1001640e,0x16),(0x10016828,12),(0x10009274,20)):
        uc.mem_write(a,raw(a,n))
    for a,n in ((0x100168ac,0x58),(0x10016834,0x1c),(0x10009438,12),(0x1000929c,20)):
        uc.mem_write(a,raw(a,n))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def word(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    put(0x10000060,0x10007748);put(0x10004b60,0,1)
    controller,table=struct.unpack('<II',raw(0x10012300,8))
    put(table+0xb0,0x100059c4);put(0x100059c4+0x148,0x2000d000,0x2000c800)
    pending=[];writes=[];wakes=[];sleeps=[]
    service_active=False;service_min_sp=0x10007000
    def code(m,a,n,u):
        nonlocal service_min_sp
        if service_active:
            service_min_sp=min(service_min_sp,m.reg_read(UC_ARM_REG_SP))
        while pending:
            target,value=pending.pop();put(target,value)
        if a==0x100168ac:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==0 and m.reg_read(UC_ARM_REG_R0)==1
            assert m.reg_read(UC_ARM_REG_SP)%8==0
            sleeps.append(a)
        if a==wake:
            wakes.append(a)
            if not real_wake:
                m.reg_write(UC_ARM_REG_R0,1);m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,u):
        if controller<=a<controller+0x200:
            writes.append((a,v))
            if a in (controller+0x144,controller+0x1bc,controller+0x1a4):
                pending.append((a,word(a)&~v))
            if a==controller+0x1b4:pending.append((a,word(a)|v))
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    # Execute the real wrapper prologue/admission, then model preemption.
    for r,v in ((UC_ARM_REG_SP,0x10004e20),(UC_ARM_REG_LR,0x10001201),
                (UC_ARM_REG_R1,0),(UC_ARM_REG_PRIMASK,0)):
        uc.reg_write(r,v)
    uc.emu_start(entry|1,entry+6,count=500)
    assert uc.reg_read(UC_ARM_REG_PC)==entry+6 and word(0x2000d4cc)==1
    writer_sp=uc.reg_read(UC_ARM_REG_SP)
    # Inject the inconsistent CUSTOM/writer state whose rejection we recover.
    put(0x2000d48c,4,9);put(0x20003cac,2,9,2,1,9,3,2,0)
    put(0x2000d4d4,2,9);put(0x2000d4dc,2,9,100,10,3,1)
    put(0x10017fd0,1,9,100,10,3,1);put(0x20003ff8,9,0)
    # Failed-epoch active IN and queued OUT, plus a newer queued SETUP.
    put(0x2000384c,2,9,2,3,10,1)
    put(0x2000384c+96,1,9,3,3,0,2,0);put(0x20003ccc,2,1)
    put(controller+0x144,1);put(controller+0x148,1);put(controller+0x1bc,1)
    uc.reg_write(UC_ARM_REG_SP,0x10007000);uc.reg_write(UC_ARM_REG_LR,0x10001201)
    uc.emu_start(0x10012029,0x10001200,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10001200
    assert uc.reg_read(UC_ARM_REG_SP)==0x10007000 and uc.reg_read(UC_ARM_REG_PRIMASK)==0
    assert word(controller+0x144)==0 and word(controller+0x1bc)==1
    assert not any(a in (controller+0x1b4,controller+0x1bc) for a,v in writes)
    assert word(0x2000d508)==0 and word(0x2000d4cc)==1 and len(wakes)==1
    put(0x10007744,3);put(0x10004b5c,3);put(0x200023e8,9);put(0x10000008,100)
    def service_turn(mask=0):
        nonlocal service_active,service_min_sp
        service_active=True;service_min_sp=0x10007000
        uc.reg_write(UC_ARM_REG_SP,0x10007000);uc.reg_write(UC_ARM_REG_LR,0x10001201)
        uc.reg_write(UC_ARM_REG_R0,9);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
        uc.reg_write(UC_ARM_REG_R1,int(service_fault!='exclusion'))
        uc.emu_start(0x1402ff81 if automatic else service|1,0x10001200,count=10000)
        service_active=False
        assert uc.reg_read(UC_ARM_REG_PC)==0x10001200
        assert uc.reg_read(UC_ARM_REG_SP)==0x10007000 and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
        used=0x10007000-service_min_sp
        assert used<=(272 if automatic else 248)+(40 if 0x1402ea00 in chunks else 24 if 0x1402e880 in chunks else 0)
        # 768-byte task allocation minus the pinned stock 64-byte frame.
        # Caller bridges and exception nesting still require separate audit.
        assert used<=704
        return uc.reg_read(UC_ARM_REG_R0)
    # A scheduled turn before the existing writer exits does not touch MMIO.
    writes.clear();assert service_turn()==0 and not writes
    assert not word(0x2000d51c+72)
    task_record=0x10007748+3*44
    assert len(sleeps)==1
    assert word(task_record+8)==0xfffffffe and word(task_record+32)==101
    assert not (word(task_record+16)&2)
    # Resume at the actual patched return using the saved wrapper frame.
    uc.reg_write(UC_ARM_REG_SP,writer_sp);uc.reg_write(UC_ARM_REG_R4,0);uc.reg_write(UC_ARM_REG_R7,20)
    uc.emu_start(epilogue|1,0x10001200,count=500)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10001200 and uc.reg_read(UC_ARM_REG_R0)==20
    assert uc.reg_read(UC_ARM_REG_SP)==0x10004e20 and word(0x2000d4cc)==0
    # Explicitly model task service; this is not proof of scheduler integration.
    writes.clear()
    if service_fault in ('task','mask','epoch'):
        before=bytes(uc.mem_read(0x2000d500,108))
        if service_fault=='task':put(0x10007744,4)
        if service_fault=='epoch':put(0x200023e8,10)
        assert service_turn(int(service_fault=='mask'))==0xffffffff and not writes
        assert bytes(uc.mem_read(0x2000d500,108))==before
        assert len(sleeps)==1
        return
    assert service_turn()==0
    assert writes==[(controller+0x1b4,1),(controller+0x1bc,1),(controller+0x1b4,0x10000)]
    assert word(0x2000d508)==1 and len(wakes)==1
    assert len(sleeps)==2
    put(controller+0x1b4,0);writes.clear()
    if service_fault=='timeout':put(0x10000008,110)
    if service_fault=='binding':put(0x20003ccc,3)
    if service_fault=='setup':put(controller+0x1ac,1)
    if service_fault=='in_pending':put(controller+0x1bc,0x10000)
    before_events=bytes(uc.mem_read(0x2000384c,124))
    before_binding=bytes(uc.mem_read(0x20003ccc,8))
    diagnostic=bytes(uc.mem_read(0x2000d500,28))
    assert service_turn()==((3 if automatic else 1) if service_fault is None else 0xffffffff)
    assert not writes and len(wakes)==1
    assert len(sleeps)==2
    if automatic and service_fault is None:
        assert bytes(uc.mem_read(0x2000d57c,44))==diagnostic+struct.pack('<IIII',9,2,1,3)
        assert word(0x2000d48c)==0 and word(0x20003cac+28)==0
        assert bytes(uc.mem_read(0x20003cac,24))==bytes(24) and word(0x20003cac+24)==2
        assert word(0x2000384c+116)==1 and word(0x2000384c+120)==0
        assert bytes(uc.mem_read(0x2000384c,12))==struct.pack('<III',3,10,1)
        assert service_turn()==2 and not writes and len(sleeps)==2
        return
    # Drained is not recovered: no owner or sticky failure is released.
    assert word(0x2000d48c)==3 and word(0x20003cac+28)==1
    assert word(0x20003cac+8)==2 and word(0x20003cac+20)==3
    if service_fault is None:
        assert bytes(uc.mem_read(0x2000d56c,16))==struct.pack('<IIII',9,2,1,3)
        assert word(0x2000384c+116)==1 and word(0x2000384c+120)==1
        assert bytes(uc.mem_read(0x2000384c,12))==struct.pack('<III',3,10,1)
        assert bytes(uc.mem_read(0x20003ccc,8))==bytes(8)
        receipt=bytes(uc.mem_read(0x2000d56c,16))
        assert service_turn()==0xffffffff and not writes and len(sleeps)==2
        assert bytes(uc.mem_read(0x2000d56c,16))==receipt
        # Complete the same failed transfer through the real ARM retirement
        # adapter; producers and task rescheduling are still fixture-owned.
        put(0x10017fd0,1,9,100,10,3,1);put(0x20003ff8,9,0)
        def retire(proof=1,mask=0):
            uc.reg_write(UC_ARM_REG_SP,0x10007000);uc.reg_write(UC_ARM_REG_LR,0x10001201)
            uc.reg_write(UC_ARM_REG_R0,9);uc.reg_write(UC_ARM_REG_R1,proof)
            uc.reg_write(UC_ARM_REG_PRIMASK,mask)
            uc.emu_start(0x1402f301,0x10001200,count=10000)
            assert uc.reg_read(UC_ARM_REG_PC)==0x10001200
            assert uc.reg_read(UC_ARM_REG_SP)==0x10007000 and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
            return uc.reg_read(UC_ARM_REG_R0)
        ranges=[(0x2000d480,0x128),(0x2000384c,124),(0x20003cac,32),
                (0x20003ccc,8),(0x10017fd0,24),(0x20003ff8,8)]
        def state():return [bytes(uc.mem_read(a,n)) for a,n in ranges]
        for address,value in ((controller+0x1ac,1),(controller+0x1bc,0x10000),
                              (controller+0x1b8,1),(0x2000d4cc,1),(0x2000d694,1),
                              (0x200023e8,10),(0x10007744,4)):
            old=word(address);put(address,value);before=state()
            assert retire()==0 and not writes and state()==before
            put(address,old)
        before=state()
        assert retire(proof=0)==0 and retire(mask=1)==0 and state()==before and not writes
        diagnostic=bytes(uc.mem_read(0x2000d500,28))
        assert retire()==1 and not writes
        assert bytes(uc.mem_read(0x2000d57c,44))==diagnostic+receipt
        assert word(0x2000d48c)==0 and word(0x20003cac+28)==0
        assert bytes(uc.mem_read(0x20003cac,24))==bytes(24) and word(0x20003cac+24)==2
        assert word(0x2000384c+116)==1 and word(0x2000384c+120)==0
        assert bytes(uc.mem_read(0x2000384c,12))==struct.pack('<III',3,10,1)
        before=state();assert retire()==0 and state()==before
        assert service_turn()==2 and not writes and len(sleeps)==2
    else:
        assert bytes(uc.mem_read(0x2000384c,124))==before_events
        assert bytes(uc.mem_read(0x20003ccc,8))==before_binding
        assert bytes(uc.mem_read(0x2000d56c,16))==bytes(16)
