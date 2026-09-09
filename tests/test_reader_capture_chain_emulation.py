"""Actual ARM capture/publication chain; modeled W1C, stubbed RTOS wake.

No DMA, bus fault, reset race or physical quiescence is modeled here.
"""
import struct
import re
import sys
from pathlib import Path
import pytest
from unicorn import (Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,
                     UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE,UC_MEM_READ,
                     UC_PROT_READ,UC_PROT_EXEC)
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_SP,UC_ARM_REG_LR,
                               UC_ARM_REG_PRIMASK,UC_ARM_REG_R4,UC_ARM_REG_R5,
                               UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,
                               UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module', params=['sram', 'spifi', 'metadata_spifi'])
def image(request):
    flash = request.param != 'sram'
    directory=combined({'sram': '--with-completion-retire-task',
                        'spifi': '--with-spifi-flush',
                        'metadata_spifi': '--with-spifi-metadata-flush'}[request.param])
    layout=(directory/'ahb-layout.txt').read_text()
    for address,name in [('20003661','tt_probe_event_next_arm'),
                         ('10089d2d','tt_probe_completion_resolve'),
                         ('10089dc9','tt_probe_completion_retire'),
                         ('20003915','tt_probe_event_task_entry'),
                         ('2000dbc1','tt_probe_completion_retire_entry')]:
        assert re.search(rf'{address}\s+\d+\s+FUNC\s+GLOBAL.*\b{name}\b',layout)
    flush_address = (0x1402e000 if request.param == 'metadata_spifi' else
                     0x1402d100 if flash else 0x2000d480)
    assert re.search(rf'{flush_address+1:08x}\s+\d+\s+FUNC\s+GLOBAL.*\btt_probe_flush_entry\b',layout)
    return [(address,(directory/name).read_bytes()) for address,name in (
        (0x2000d9a4,'flush-capture-task.bin'),(0x2000d954,'flush-capture.bin'),
        (0x2000d880,'completion-ack.bin'),(0x10089c84,'completion-code.bin'),
        (0x20003cd4,'completion-ingress.bin'),(0x2000da54,'flush-capture-entry.bin'),
        (0x20003d74,'flush-begin.bin'),(0x20003e8c,'flush-begin-task.bin'),
        (0x20003f0c,'flush-begin-entry.bin'),
        (flush_address,'spifi-flush.bin' if flash else 'usb-gap-flush.bin'),
        (0x200035a0,'event-code.bin'),(0x20003914,'event-task.bin'),
        (0x200039cc,'event-retire.bin'),(0x2000da68,'event-retire-guard.bin'),
        (0x2000db3c,'completion-retire-task.bin'),
        (0x2000dbc0,'completion-retire-entry.bin'))]


def execute(image,d,*,pending=True,wake=1,epoch=8,tick=9,owner=1,full=False,
            aligned_entry=False,stack_skew=0,run_flush=False,flush_failure=None,
            retire=False,admitted_retire=False):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    flash_entries = [address for address, _ in image if 0x1402d100 <= address < 0x14030000]
    assert len(flash_entries) <= 1
    flash = bool(flash_entries)
    flush_entry = flash_entries[0] if flash else 0x2000d480
    for address,size in ((0x10000000,0x20000),(0x10080000,0x10000),
                          (0x20000000,0x11000),(0x40006000,0x1000)):
        uc.mem_map(address,size)
    if flash: uc.mem_map(0x1402d000,0x3000)
    for address,data in image: uc.mem_write(address,data)
    if flash: uc.mem_protect(0x1402d000,0x3000,UC_PROT_READ|UC_PROT_EXEC)
    def put(address,*words): uc.mem_write(address,struct.pack('<'+'I'*len(words),*words))
    def get(address,n=1): return struct.unpack('<'+'I'*n,uc.mem_read(address,4*n))
    signal,stop,sleep=0x200037a8,0x2000fff0,0x100168ac if flash else 0x20003580
    for address in (signal,stop,sleep): uc.mem_write(address,bytes.fromhex('7047'))
    put(0x10007744,3); put(0x10004b5c,3)
    put(0x200023e8,epoch); put(0x10000008,tick)
    sub,events,binding,attempt=0x20003cac,0x2000384c,0x20003ccc,0x2000d694
    put(sub+12*d,1,7,2); put(sub+12*(1-d),2,7,2); put(sub+24,2,0)
    put(attempt,8,0,10,0,1,d,1,owner,7)
    if full:
        for index in range(8): put(events+12*index,index+1,6,1)
        put(events+108,8,0,8,0)
    bit=1<<(16*d); otherbit=1<<(16*(1-d))
    hardware=[otherbit|4|(bit if pending else 0)]
    trace=[]; returned=[]
    flush_trace=[]
    saved_other=get(sub+12*(1-d),3)
    saved_attempt=get(attempt,9)
    saved_regs={reg:0x44444444+i for i,reg in enumerate((UC_ARM_REG_R4,
        UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8))}
    for reg,value in saved_regs.items(): uc.reg_write(reg,value)
    def memory(machine,access,address,size,value,user):
        assert address==0x400061bc and size==4
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        if access==UC_MEM_READ:
            trace.append('read'); put(address,hardware[0])
        else:
            trace.append('ack')
            # State publication precedes the actual selected-bit W1C store.
            assert value==bit and get(sub+12*d,3)==(1,7,3)
            assert get(binding+4*d)==(1,) and get(events,3)==(1,7,2+d)
            assert get(events+116)==(1,)
            hardware[0]&=~value
    def code(machine,address,size,user):
        if address in (0x2000d9a4,0x2000d954,0x2000d880,0x10089c84,signal):
            assert machine.reg_read(UC_ARM_REG_SP)%8==0
        if address==signal:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==0
            trace.append('wake'); machine.reg_write(UC_ARM_REG_R0,wake)
        elif address==sleep:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==0
            assert machine.reg_read(UC_ARM_REG_R0)==1
            flush_trace.append('sleep')
        elif address==stop:
            returned.append(True); machine.emu_stop()
    def flush_memory(machine,access,address,size,value,user):
        assert address in (0x400061b0,0x400061b4,0x400061b8) and size==4
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        if access==UC_MEM_READ:
            stuck={'flush':0x400061b4,'active':0x400061b8,'prime':0x400061b0}
            flush_trace.append(('read',address))
            put(address,bit if stuck.get(flush_failure)==address else 0)
        else:
            assert address==0x400061b4 and value==bit
            flush_trace.append('flush')
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory,begin=0x400061bc,end=0x400061bf)
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,flush_memory,
                begin=0x400061b0,end=0x400061bb)
    original_sp=0x20010ff0-stack_skew
    if run_flush:
        assert epoch==8 and owner==1
        put(attempt,*([0]*9))
        def invoke(entry,args):
            returned.clear()
            uc.reg_write(UC_ARM_REG_SP,original_sp)
            uc.reg_write(UC_ARM_REG_LR,stop|1)
            for register,value in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,
                                      UC_ARM_REG_R2,UC_ARM_REG_R3),args):
                uc.reg_write(register,value)
            uc.emu_start(entry|1,0,count=2000)
            assert returned and uc.reg_read(UC_ARM_REG_SP)==original_sp
            assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
            for register,value in saved_regs.items(): assert uc.reg_read(register)==value
            return uc.reg_read(UC_ARM_REG_R0)
        put(original_sp,2)  # initializer fifth argument: two flush turns
        assert invoke(0x20003f0c,(d,1,7,10))==1
        assert get(attempt,9)==(8,tick,10,2,0,d,0,1,7)
        assert invoke(flush_entry,(d,))==0
        assert flush_trace==['flush','sleep']
        if flush_failure=='timeout': put(0x10000008,tick+10)
        if flush_failure=='epoch': put(0x200023e8,9)
        if flush_failure=='owner':
            put(sub+12*d,3,7,2); put(sub+24,3)
        if flush_failure in ('flush','prime','active'):
            assert invoke(flush_entry,(d,))==0
            expected_trace=['flush','sleep',('read',0x400061b4),
                            ('read',0x400061b8),('read',0x400061b0)]
            if flush_failure=='active': expected_trace+=['flush']
            assert flush_trace==expected_trace+['sleep']
            # Budget exhausted: return FAILED without another read/write/sleep.
            previous=list(flush_trace)
            assert invoke(flush_entry,(d,))==2 and flush_trace==previous
        elif flush_failure:
            assert flush_failure in ('timeout','epoch','owner')
            assert invoke(flush_entry,(d,))==2
            assert flush_trace==['flush','sleep']
        else:
            assert invoke(flush_entry,(d,))==1
            assert flush_trace==['flush','sleep',('read',0x400061b4),
                                ('read',0x400061b8),('read',0x400061b0)]
            assert get(attempt,9)==(8,tick,10,0,1,d,1,1,7)
        if flush_failure:
            assert get(attempt+24)==(2,) and get(attempt+28,2)==(1,7)
            previous=list(flush_trace)
            assert invoke(flush_entry,(d,))==2 and flush_trace==previous
        assert get(original_sp)==(2,)  # original caller argument preserved
        saved_attempt=get(attempt,9)
        returned.clear()
    uc.reg_write(UC_ARM_REG_SP,original_sp)
    uc.reg_write(UC_ARM_REG_LR,stop|1); uc.reg_write(UC_ARM_REG_R0,1)
    uc.emu_start(0x2000da55 if aligned_entry else 0x2000d9a5,0,count=2000)
    assert returned and uc.reg_read(UC_ARM_REG_SP)==original_sp
    for reg,value in saved_regs.items(): assert uc.reg_read(reg)==value
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
    assert get(sub+12*(1-d),3)==saved_other and get(attempt,9)==saved_attempt
    capture_result=uc.reg_read(UC_ARM_REG_R0)
    if retire:
        assert capture_result==2 and wake and pending and not full
        record,token_output=(0x10004e5c if admitted_retire else 0x20010000),0x20010010
        # This harness provides the guard around internal resolve/retire.
        # It is NOT a new live-safe admission adapter.
        def call(entry,args,masked):
            returned.clear()
            call_sp=original_sp if entry in (0x20003914,0x200039cc,0x2000dbc0) else 0x20010ff0
            uc.reg_write(UC_ARM_REG_SP,call_sp)
            uc.reg_write(UC_ARM_REG_LR,stop|1)
            uc.reg_write(UC_ARM_REG_PRIMASK,masked)
            for register,value in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2),args):
                uc.reg_write(register,value)
            uc.emu_start(entry|1,0,count=2000)
            assert returned and uc.reg_read(UC_ARM_REG_SP)==call_sp
            assert uc.reg_read(UC_ARM_REG_PRIMASK)==masked
            for register,value in saved_regs.items(): assert uc.reg_read(register)==value
            return uc.reg_read(UC_ARM_REG_R0)
        def state():
            return bytes(uc.mem_read(sub,32)+uc.mem_read(events,124)+
                         uc.mem_read(binding,8)+uc.mem_read(record,12))
        def retire_call(quiet):
            if admitted_retire:
                return call(0x2000dbc0,(0x100059c4,record,quiet),0)
            return call(0x10089dc8,(record,quiet),1)
        put(record,1,7,2+d)
        previous=state()
        # A fabricated copy of a QUEUED event is not a claimed event.
        assert retire_call(1)==0 and state()==previous
        # Real queue claim reports STALE because epoch has advanced to 8.
        if admitted_retire:
            assert call(0x20003914,(0x100059c4,record),0)==3
        else:
            assert call(0x20003660,(record,0x200023e8),0)==3
        assert get(record,3)==(1,7,2+d) and get(events+96,3)==(1,7,2+d)
        assert call(0x10089d2c,(record,token_output),1)==1
        assert get(token_output,2)==(1,7)
        previous=state()
        if admitted_retire:
            assert call(0x200039cc,(0x100059c4,record),0)==0 and state()==previous
        assert retire_call(0)==0 and state()==previous
        put(record,2,7,2+d)
        previous=state()
        assert retire_call(1)==0 and state()==previous
        put(record,1,7,2+d)
        # Separate fixture authorization, NOT inferred from flush or STALE.
        assert retire_call(1)==1
        assert get(record,3)==get(events+96,3)==(0,0,0)
        assert get(sub+12*d,3)==(0,0,0) and get(binding+4*d)==(0,)
        previous=state()
        assert retire_call(1)==0 and state()==previous
        assert get(sub+12*(1-d),3)==saved_other and get(attempt,9)==saved_attempt
        uc.reg_write(UC_ARM_REG_PRIMASK,0)
    return dict(result=capture_result,trace=trace,bits=hardware[0],
        slot=get(sub+12*d,3),binding=get(binding+4*d)[0],count=get(events+116)[0],
        failures=(get(sub+28)[0],get(events+120)[0]))


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('wake',[0,1])
def test_real_publication_before_selected_ack(image,d,wake):
    got=execute(image,d,wake=wake)
    assert got==dict(result=2 if wake else 0,trace=['read','ack','wake'],
        bits=(1<<(16*(1-d)))|4,slot=(1,7,3),binding=1,count=1,
        failures=(0,0) if wake else (1,1))


@pytest.mark.parametrize('d',[0,1])
def test_absent_pending_bit_keeps_armed_owner(image,d):
    got=execute(image,d,pending=False)
    assert got['result']==1 and got['trace']==['read']
    assert got['slot']==(1,7,2) and got['binding']==got['count']==0


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('override',[{'epoch':9},{'tick':10},{'owner':3}])
def test_stale_attempt_never_accesses_complete(image,d,override):
    got=execute(image,d,**override)
    assert got['result']==0 and got['trace']==['wake']
    assert got['slot']==(1,7,2) and got['binding']==got['count']==0
    assert got['failures']==(0,0)


@pytest.mark.parametrize('d',[0,1])
def test_queue_overflow_never_acknowledges(image,d):
    got=execute(image,d,full=True)
    assert got['result']==0 and got['trace']==['read','wake']
    assert got['bits']==0x10005 and got['failures']==(1,1)
    assert got['slot']==(1,7,3) and got['binding']==0 and got['count']==8


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('stack_skew',[0,4])
@pytest.mark.parametrize('override',[{}, {'wake':0}, {'owner':3}, {'pending':False}])
def test_alignment_wrapper_preserves_original_stack(image,d,stack_skew,override):
    expected=execute(image,d,**override)
    assert execute(image,d,aligned_entry=True,stack_skew=stack_skew,**override)==expected


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('stack_skew',[0,4])
@pytest.mark.parametrize('override',[{}, {'wake':0}, {'pending':False}, {'full':True}])
def test_initializer_flush_and_capture_chain(image,d,stack_skew,override):
    expected=execute(image,d,**override)
    assert execute(image,d,aligned_entry=True,stack_skew=stack_skew,
                   run_flush=True,**override)==expected


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('stack_skew',[0,4])
@pytest.mark.parametrize('failure',['flush','prime','active','timeout','epoch','owner'])
def test_flush_failure_never_acknowledges_or_releases(image,d,stack_skew,failure):
    got=execute(image,d,aligned_entry=True,stack_skew=stack_skew,
                run_flush=True,flush_failure=failure)
    assert got==dict(result=0,trace=['wake'],bits=0x10005,
        slot=(3 if failure=='owner' else 1,7,2),binding=0,count=0,failures=(0,0))


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('stack_skew',[0,4])
def test_real_claim_and_separately_authorized_retirement(image,d,stack_skew):
    got=execute(image,d,run_flush=True,aligned_entry=True,stack_skew=stack_skew,retire=True)
    assert got==dict(result=2,trace=['read','ack','wake'],bits=(1<<(16*(1-d)))|4,
                     slot=(0,0,0),binding=0,count=0,failures=(0,0))


@pytest.mark.parametrize('d',[0,1])
@pytest.mark.parametrize('stack_skew',[0,4])
def test_task_facing_claim_and_completion_retirement(image,d,stack_skew):
    got=execute(image,d,run_flush=True,aligned_entry=True,stack_skew=stack_skew,
                retire=True,admitted_retire=True)
    assert got==dict(result=2,trace=['read','ack','wake'],bits=(1<<(16*(1-d)))|4,
                     slot=(0,0,0),binding=0,count=0,failures=(0,0))
