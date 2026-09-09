"""Combined diagnostics/lifecycle fit and retained execution, not flash proof."""
import re
import struct
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_live_diagnostic_layout import execute_diagnostics
from completion_execution_harness import verify_completion
from test_metadata_status_capture_route import run_full_capture
from test_metadata_transfer_finish_arm import execute_finish
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS
from unicorn.arm_const import *

def verify_retained(first,second,private=False):
    files={p.name:p.read_bytes() for p in first.glob('*.bin')}
    assert files=={p.name:p.read_bytes() for p in second.glob('*.bin')}
    layout=(first/'ahb-layout.txt').read_text()
    spans={name:(int(a,16),int(n,16)) for name,a,n in re.findall(
        r'\]\s+(\S+)\s+PROGBITS\s+([0-9a-f]+)\s+\w+\s+([0-9a-f]+)',layout)}
    ordered=sorted((a,a+n,name) for name,(a,n) in spans.items() if n)
    for left,right in zip(ordered,ordered[1:]):assert left[1]<=right[0],(left,right)
    reset_lease=spans.get('.reset_intercept',(0,0))[1]>0
    expected={'.payload':(0x1001731c,2654 if reset_lease else 2696),'.ahb_state':(0x200020a4,1344),
        '.flush_begin':(0x10017d7c if reset_lease else 0x10017da4,280),'.flush_begin_task':(0x1402f144,138),
        '.flush_begin_entry':(0x20003fb0,42),'.flash_metadata':(0x1402e8e8,108),
        '.metadata_lower_entry':(0x1402e954,76),'.in_attribution':(0x1402fedc,224),
        '.root_policy_lifecycle_build':(0x1402d998,72),
        '.root_policy_lifecycle_descriptor':(0x1402de5c,104),
        '.out_attribution':(0x1402df28,208),
        '.root_policy_lifecycle_validate':(0x1402f074,124),
        '.root_policy_lifecycle_entry':(0x1402f94c,90)}
    for name,span in expected.items():assert spans[name]==span,(name,spans[name])
    assert 'There are no relocations' in layout
    assert not subprocess.check_output(['llvm-nm','-u',str(first/'ahb-state.elf')],text=True).strip()
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(first/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    assert symbols['phase3_monitor']==0x200022c8
    assert symbols['tt_probe_submissions']==0x20003ee8
    assert symbols['tt_status_attribution_provider']==0x1402fedc
    assert symbols['tt_out_irq_attribution']==0x1402df28
    assert symbols['tt_metadata_cancel_terminal']==0x10001020  # still not production
    execute_diagnostics(first,symbols,spans['.ahb_code'][0])
    verify_completion(first,symbols)
    finish_chunks={spans['.'+name][0]:files['lifecycle-'+name+'.bin'] for name in
                   ('finish_core','finish_checks','finish_resolve','finish_io')}
    for name in ('shared-submission','shared-controller'):
        finish_chunks[spans['.'+name.replace('-','_')][0]]=files[name+'.bin']
    addresses=tuple(symbols[name] for name in
        ('tt_metadata_epoch','tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
    for fault in (None,'proof','mask','task','writer','cancel','epoch','event','out',
        'basepri','faultmask','unprivileged','context','in','in_error','out_error',
        'setup','prime_in','prime_out','flush_in','flush_out','active_in','active_out',
        'complete_in','complete_out'):
        execute_finish(finish_chunks,fault,addresses,private=private)
    if private:
        for fault in ('private_serial','private_epoch','private_code'):
            execute_finish(finish_chunks,fault,addresses,private=True)
    chunks={a:files['lifecycle-'+name+'.bin'] for a,name in (
        (0x10012100,'status_patch'),(0x10017ff0,'status_veneer'),
        (0x1402f000,'status_capture'),(0x1402f100,'status_route'))}
    chunks[0x1402db50]=files['shared-submission.bin']
    for token in (0,0x8000,0x18008,0xffffffff):
        for bits in (0x10000,0x10001):
            run_full_capture(chunks,token,bits,
                (files['lifecycle-in_attribution.bin'],0x20003ee8,0x1402fedc))
    verify_retained_out_attribution(files['lifecycle-out_attribution.bin'],symbols)


def verify_retained_out_attribution(code,symbols):
    """Execute the linked checker against its composed lifecycle objects."""
    sub=symbols['tt_probe_submissions']
    changes={
        'writer':(0x2000d4cc,1),'lease':(0x2000d48c,3),
        'lease_epoch':(0x2000d490,8),'failed':(sub+28,1),
        'saved':(0x2000d4d4,3),'slot':(sub+8,0),
        'observer':(0x2000d4dc,3),'timeout':(0x2000d4e8,0),
        'result':(0x2000d4f0,4),'dtd':(0x10005b0c,0x2000d020),
        'qh':(0x10005b10,0x2000c840),
    }
    for fault in (None,'mask','privilege',*changes):
        uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
        for address,size in ((0x10000000,0x20000),(0x20000000,0x4000),
                             (0x2000d000,0x1000),(0x1402d000,0x3000)):
            uc.mem_map(address,size)
        uc.mem_write(symbols['tt_out_irq_attribution'],code)
        def put(address,*values):
            uc.mem_write(address,struct.pack('<'+'I'*len(values),*values))
        put(sub,2,9,2,0,0,0,2,0)
        put(0x2000d48c,4,9);put(0x2000d4cc,0);put(0x2000d4d4,2,9)
        put(0x2000d4dc,2,9,100,10,3,2)
        put(0x10005b0c,0x2000d000,0x2000c800)
        if fault in changes:put(*changes[fault])
        before=(bytes(uc.mem_read(0x20000000,0x4000)),bytes(uc.mem_read(0x2000d000,0x1000)))
        mask=int(fault not in ('mask','privilege'));sp,stop=0x10007000,0x10001020
        for register,value in ((UC_ARM_REG_R0,2),(UC_ARM_REG_R1,9),
            (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,mask),
            (UC_ARM_REG_CONTROL,int(fault=='privilege'))):uc.reg_write(register,value)
        uc.emu_start(symbols['tt_out_irq_attribution']|1,stop,count=1000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_R0)==int(fault is None)
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
        assert before==(bytes(uc.mem_read(0x20000000,0x4000)),bytes(uc.mem_read(0x2000d000,0x1000)))

def test_retained_lifecycle():
    verify_retained(combined('--with-live-diagnostics-lifecycle'),
                    combined('--with-live-diagnostics-lifecycle'))
