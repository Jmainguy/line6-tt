import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope='module')
def finish_code(tmp_path_factory):
    return build_finish(tmp_path_factory.mktemp('transfer-finish'))

@pytest.fixture(scope='module')
def private_finish_code(tmp_path_factory):
    return build_finish(tmp_path_factory.mktemp('private-transfer-finish'),True)

def build_finish(folder,private=False,terminal=False):
    outputs=[]
    for name in ('a','b'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-Wall','-Wextra','-Werror',*(['-DTT_TASK_PRIVATE_EVENT'] if private else []),
            '-c',str(ROOT/'tests/metadata_transfer_finish_arm_probe.c'),'-o',str(obj)],check=True)
        objects=[str(obj)]
        if terminal:
            route=folder/(name+'-terminal.o')
            subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                '-c',str(ROOT/'tests/metadata_finish_task_terminal.S'),'-o',str(route)],check=True)
            objects.append(str(route))
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-transfer-finish-arm.ld'),*objects,'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        data=binary.read_bytes()
        if terminal:
            route_binary=folder/(name+'-terminal.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.terminal='+str(route_binary),str(elf)],check=True)
            data={0x1402d100:data,0x1402f800:route_binary.read_bytes()}
        outputs.append(data)
    assert outputs[0]==outputs[1]
    print('finish ARM bytes',len(outputs[0]));return outputs[0]

@pytest.mark.parametrize('fault',[None,'proof','mask','task','writer','cancel','epoch','event','out',
    'basepri','faultmask','unprivileged','context','in',
    'in_error','out_error','setup','prime_in','prime_out','flush_in','flush_out',
    'active_in','active_out','complete_in','complete_out'])
def test_finish_arm(finish_code,fault):
    execute_finish(finish_code,fault)


def execute_finish(finish_code,fault,addresses=None,private=False,terminal=False,stack_offset=0,terminal_addresses=None,next_event=None):
    terminal_entry,cleanup_entry,loop_stop,fault_stop=terminal_addresses or (0x1402f800,0x1402d100,0x10001040,0x10001060)
    epoch_address,sub,events,bindings=addresses or (0x200023e8,0x20003cac,0x2000384c,0x20003ccc)
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),
                (0x1402d000,0x3000),(0x40006000,0x1000)):uc.mem_map(a,n)
    if isinstance(finish_code,dict):
        for a,b in finish_code.items():uc.mem_write(a,b)
        entry=0x1402e4d5 if 0x1402e4d4 in finish_code else 0x1402e509
        if terminal:entry=terminal_entry|1
    else:
        uc.mem_write(0x1402d100,finish_code);entry=0x1402d101
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    queued_epoch=next_event[0] if next_event else 10
    if next_event:
        assert terminal and private and fault is None
        put(0x10004b58,0xdeadbeef);put(0x10004b68,1)
    sp,stop=0x10004e20-stack_offset,0x10001020
    if terminal:stop=fault_stop if fault else loop_stop
    if private:
        put(0x10004e5c,3 if fault=='private_serial' else 2,
            10 if fault=='private_epoch' else 9,3 if fault=='private_code' else 2)
        private_before=bytes(uc.mem_read(0x10004e5c,12))
    put(0x10007744,4 if fault=='task' else 3);put(0x10004b5c,3)
    put(epoch_address,10 if fault=='epoch' else 9);put(0x20003ff8,9,0)
    put(sub,2,9,3,1,9,3,2,0);put(bindings,2,0)
    put(events+96,2,9,2,3,2,1,0);put(events+24,3,queued_epoch,1)
    put(0x2000d480,1,9,0x8040 if fault=='in_error' else 0x8000)
    put(0x2000d4f4,2,9,0x8040 if fault=='out_error' else 0x8000)
    put(0x2000d48c,4,9);put(0x2000d4cc,int(fault=='writer'))
    put(0x2000d4d4,2,9);put(0x2000d4dc,2,9,100,10,3,1)
    put(0x10017fd0,1,9,90,10,3,1);put(0x2000d694,int(fault=='cancel'))
    for name,address in [('prime',0x400061b0),('flush',0x400061b4),
                         ('active',0x400061b8),('complete',0x400061bc)]:
        put(address,0x80008|(0x10000 if fault==name+'_in' else 1 if fault==name+'_out' else 0))
    put(0x400061ac,int(fault=='setup'))
    put(sp,9,int(fault!='proof'))
    ranges=[(sub,24),(events+96,12),(bindings,4),
            (0x2000d480,76),(0x2000d4d4,44),(0x10017fd0,24)]
    if private:ranges.append((0x10004e5c,12))
    writes=[]
    def write(m,access,a,n,v,user):
        if sp-384<=a and a+n<=sp:return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        assert any(b<=a and a+n<=b+s for b,s in ranges),(hex(a),n)
        writes.append((a,n))
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_BASEPRI,1 if fault=='basepri' else 0)
    uc.reg_write(UC_ARM_REG_FAULTMASK,int(fault=='faultmask'))
    uc.reg_write(UC_ARM_REG_CONTROL,int(fault=='unprivileged'))
    preserved={UC_ARM_REG_R4:0x100059c4,UC_ARM_REG_R5:55,UC_ARM_REG_R6:66,
        UC_ARM_REG_R7:77,UC_ARM_REG_R8:88,UC_ARM_REG_R9:99,UC_ARM_REG_R10:110,
        UC_ARM_REG_R11:121}
    for r,v in preserved.items():uc.reg_write(r,v)
    for r,v in ((UC_ARM_REG_R0,0 if fault=='context' else 0x100059c4),(UC_ARM_REG_R1,3 if fault=='event' else 2),
        (UC_ARM_REG_R2,2 if fault=='in' else 1),(UC_ARM_REG_R3,3 if fault=='out' else 2),(UC_ARM_REG_SP,sp),
        (UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,int(fault=='mask'))):uc.reg_write(r,v)
    calls=[]
    if terminal:
        def check_call(m,a,n,user):
            if a!=cleanup_entry:return
            call_sp=m.reg_read(UC_ARM_REG_SP)
            assert call_sp%8==0
            assert bytes(m.mem_read(call_sp,8))==struct.pack('<II',9,int(fault!='proof'))
            assert [m.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]==[
                0x100059c4,3 if fault=='event' else 2,2 if fault=='in' else 1,3 if fault=='out' else 2]
            calls.append(a)
        uc.hook_add(UC_HOOK_CODE,check_call)
    uc.emu_start(entry,stop,count=10000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==int(fault=='mask')
    assert uc.reg_read(UC_ARM_REG_R0)==(0x100059c4 if terminal and fault else int(fault is None))
    if terminal:
        assert len(calls)==int(fault!='context')
        assert all(uc.reg_read(r)==v for r,v in preserved.items())
        assert uc.reg_read(UC_ARM_REG_LR)==stop|1
        assert bytes(uc.mem_read(sp,8))==struct.pack('<II',9,int(fault!='proof'))
        if fault:assert uc.reg_read(UC_ARM_REG_R1)==0x10004e5c
    if fault is not None:
        assert not writes
        if private:assert bytes(uc.mem_read(0x10004e5c,12))==private_before
    else:
        for a,n in ranges:assert bytes(uc.mem_read(a,n))==bytes(n)
        assert bytes(uc.mem_read(sub+24,8))==struct.pack('<II',2,0)
        assert bytes(uc.mem_read(events+24,12))==struct.pack('<III',3,queued_epoch,1)
        assert bytes(uc.mem_read(0x20003ff8,8))==struct.pack('<II',9,0)
    if next_event:
        # Continue the SAME emulator and state after proving actual cleanup.
        # No ownership, private-record, epoch or queue repair between stages.
        queued_epoch,wait_entry,signal_entry,stale_entry=next_event
        from test_reader_stock_mask import stock_bytes
        uc.mem_write(0x10012818,stock_bytes()(0x10012818,0x18))
        ranges=[(events,124),(0x10004e5c,12)]
        destinations=[]
        def next_instruction(m,a,n,user):
            if a in (wait_entry,signal_entry):
                raise AssertionError('already queued event must not wait or signal')
            if a in (0x10012830,stale_entry,fault_stop):
                destinations.append(a);m.emu_stop()
        uc.hook_add(UC_HOOK_CODE,next_instruction)
        uc.emu_start(loop_stop|1,0,count=3000)
        assert destinations==[0x10012830 if queued_epoch==9 else stale_entry]
        expected=struct.pack('<III',3,queued_epoch,1)
        assert bytes(uc.mem_read(events+96,12))==expected
        assert bytes(uc.mem_read(0x10004e5c,12))==expected
        assert bytes(uc.mem_read(events+24,12))==expected
        assert bytes(uc.mem_read(events+108,16))==struct.pack('<IIII',3,3,0,0)
        assert bytes(uc.mem_read(0x10004b58,4))==struct.pack('<I',0xdeadbeef)
        assert bytes(uc.mem_read(0x10004b68,4))==struct.pack('<I',1)
        assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==0
        assert all(uc.reg_read(r)==v for r,v in preserved.items())

@pytest.mark.parametrize('fault',[None,'proof','mask','task','writer','cancel','epoch','event','out',
    'basepri','faultmask','unprivileged','context','in','in_error','out_error',
    'setup','prime_in','prime_out','flush_in','flush_out','active_in','active_out',
    'complete_in','complete_out','private_serial','private_epoch','private_code'])
def test_private_record_cleanup(private_finish_code,fault):
    execute_finish(private_finish_code,fault,private=True)
