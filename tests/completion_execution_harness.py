"""Actual linked completion resolution/retirement with synthetic owned state.

Caller-held IRQ exclusion and quiescence are explicit inputs, not hardware proof.
"""
import struct
import re
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *


def verify_completion(build,symbols):
    count=0
    for direction in (0,1):
        for fault in (None,'serial','epoch','code','unclaimed','binding','armed','not_quiescent'):
            uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
            uc.mem_map(0x10000000,0x20000)
            uc.mem_map(0x10080000,0xa000)
            uc.mem_map(0x20000000,0x4000)
            uc.mem_write(symbols['tt_probe_completion_publish'],(build/'completion-code.bin').read_bytes())
            sub,events,binding=(symbols[n] for n in
                ('tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
            sw=[0]*8
            sw[direction*3:direction*3+3]=[7,2,2 if fault=='armed' else 3]
            sw[6]=7
            ew=[0]*31
            if fault!='unclaimed': ew[24:27]=[8,2,2+direction]
            ew[27:29]=[8,1]
            bw=[0,0]
            bw[direction]=9 if fault=='binding' else 8
            for address,words in ((sub,sw),(events,ew),(binding,bw)):
                uc.mem_write(address,struct.pack('<'+'I'*len(words),*words))
            event,out,sp,stop=0x10002000,0x10002100,0x10006000,0x10001000
            event_words=[8,2,2+direction]
            if fault=='serial': event_words[0]=9
            if fault=='epoch': event_words[1]=3
            if fault=='code': event_words[2]=3-direction
            original_event=struct.pack('<3I',*event_words)
            uc.mem_write(event,original_event)
            uc.mem_write(out,b'\xa5'*8)
            before=bytes(uc.mem_read(0x20000000,0x4000))
            def write(machine,access,address,size,value,user):
                assert any(lo<=address and address+size<=hi for lo,hi in
                    ((sub,sub+32),(events,events+124),(binding,binding+8),
                     (event,event+12),(out,out+8),(sp-256,sp)))
                assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            uc.hook_add(UC_HOOK_MEM_WRITE,write)
            def invoke(name,a,b):
                for r,v in ((UC_ARM_REG_R0,a),(UC_ARM_REG_R1,b),(UC_ARM_REG_SP,sp),
                            (UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,1)):
                    uc.reg_write(r,v)
                uc.emu_start(symbols[name]|1,stop,count=10000)
                assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
                assert uc.reg_read(UC_ARM_REG_PRIMASK)==1
                return uc.reg_read(UC_ARM_REG_R0)
            resolved=fault in (None,'not_quiescent')
            assert invoke('tt_probe_completion_resolve',event,out)==int(resolved)
            assert bytes(uc.mem_read(out,8))==(struct.pack('<2I',7,2) if resolved else b'\xa5'*8)
            assert bytes(uc.mem_read(0x20000000,0x4000))==before
            retired=fault is None
            assert invoke('tt_probe_completion_retire',event,int(fault!='not_quiescent'))==int(retired)
            expected=bytearray(before)
            if retired:
                for address,size in ((sub+direction*12,12),(events+96,12),(binding+direction*4,4)):
                    expected[address-0x20000000:address-0x20000000+size]=bytes(size)
            assert bytes(uc.mem_read(0x20000000,0x4000))==expected
            assert bytes(uc.mem_read(event,12))==(bytes(12) if retired else original_event)
            # A duplicate retirement must not touch newly empty state.
            if retired:
                assert invoke('tt_probe_completion_retire',event,1)==0
                assert bytes(uc.mem_read(0x20000000,0x4000))==expected
            count+=1
    print(f'{count} actual completion resolve/retire cases passed')
    verify_publication(build,symbols)
    verify_publish_claim_retire(build,symbols)


def verify_publication(build,symbols):
    cases=0
    for direction in (0,1):
        for fault in (None,'bound','full','serial_exhausted','unarmed','done','queue_corrupt','wrap'):
            uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
            uc.mem_map(0x10000000,0x20000)
            uc.mem_map(0x10080000,0xa000)
            uc.mem_map(0x20000000,0x4000)
            uc.mem_write(symbols['tt_probe_completion_publish'],(build/'completion-code.bin').read_bytes())
            sub,events,binding=(symbols[n] for n in ('tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
            sw=[0]*8
            sw[direction*3:direction*3+3]=[7,2,1 if fault=='unarmed' else 3 if fault=='done' else 2]
            sw[6]=7
            ew=[0]*31
            ew[27]=0xfffffffe if fault=='serial_exhausted' else 8
            ew[28]=8 if fault=='queue_corrupt' else 7 if fault=='wrap' else 0
            ew[29]=8 if fault=='full' else 1 if fault=='wrap' else 0
            bw=[0,0]
            if fault=='bound': bw[direction]=8
            for address,words in ((sub,sw),(events,ew),(binding,bw)):
                uc.mem_write(address,struct.pack('<'+'I'*len(words),*words))
            before=bytes(uc.mem_read(0x20000000,0x4000))
            sp,stop=0x10006000,0x10001000
            def write(machine,access,address,size,value,user):
                assert any(lo<=address and address+size<=hi for lo,hi in
                    ((sub,sub+32),(events,events+124),(binding,binding+8),(sp-256,sp)))
                assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            uc.hook_add(UC_HOOK_MEM_WRITE,write)
            def invoke():
                for reg,value in ((UC_ARM_REG_R0,direction),(UC_ARM_REG_SP,sp),
                                  (UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,1)):
                    uc.reg_write(reg,value)
                uc.emu_start(symbols['tt_probe_completion_publish']|1,stop,count=10000)
                assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
                assert uc.reg_read(UC_ARM_REG_PRIMASK)==1
                return uc.reg_read(UC_ARM_REG_R0)
            accepted=fault in (None,'wrap')
            assert invoke()==int(accepted)
            if accepted:
                tail=(ew[28]+ew[29])&7
                ew[tail*3:tail*3+3]=[9,2,2+direction]
                ew[27]=9
                ew[29]+=1
                sw[direction*3+2]=3
                bw[direction]=9
            else:
                sw[7]=ew[30]=1
                if fault in ('full','serial_exhausted'): sw[direction*3+2]=3
            def expected_bank():
                result=bytearray(before)
                for address,words in ((sub,sw),(events,ew),(binding,bw)):
                    raw=struct.pack('<'+'I'*len(words),*words)
                    result[address-0x20000000:address-0x20000000+len(raw)]=raw
                return result
            assert bytes(uc.mem_read(0x20000000,0x4000))==expected_bank()
            if accepted:
                # Duplicate notification poisons both owners without dequeue,
                # slot release, binding overwrite, or second event publication.
                assert invoke()==0
                sw[7]=ew[30]=1
                assert bytes(uc.mem_read(0x20000000,0x4000))==expected_bank()
            cases+=1
    print(f'{cases} actual completion publication cases passed')


def verify_publish_claim_retire(build,symbols):
    """Actual queued path; no semaphore wait or hardware attribution simulated."""
    layout=(build/'ahb-layout.txt').read_text()
    event_code=int(re.search(r'\.event_code\s+PROGBITS\s+([0-9a-f]+)',layout)[1],16)
    for direction in (0,1):
        for current_epoch in (2,3):
            uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
            for base,size in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
                uc.mem_map(base,size)
            uc.mem_write(symbols['tt_probe_completion_publish'],(build/'completion-code.bin').read_bytes())
            uc.mem_write(event_code,(build/'event-code.bin').read_bytes())
            sub,events,binding=(symbols[n] for n in ('tt_probe_submissions','tt_probe_events','tt_probe_bindings'))
            sw=[0]*8
            sw[direction*3:direction*3+3]=[7,2,2]
            sw[6]=7
            uc.mem_write(sub,struct.pack('<8I',*sw))
            event,out,generation,sp,stop=0x10002000,0x10002100,0x10002200,0x10006000,0x10001000
            uc.mem_write(event,b'\xa5'*12)
            uc.mem_write(out,b'\xa5'*8)
            uc.mem_write(generation,struct.pack('<I',current_epoch))
            def write(machine,access,address,size,value,user):
                assert any(lo<=address and address+size<=hi for lo,hi in
                    ((sub,sub+32),(events,events+124),(binding,binding+8),
                     (event,event+12),(out,out+8),(sp-256,sp)))
                if not sp-256<=address<sp:
                    assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            uc.hook_add(UC_HOOK_MEM_WRITE,write)
            def invoke(name,a,b=0,mask=1):
                for reg,value in ((UC_ARM_REG_R0,a),(UC_ARM_REG_R1,b),(UC_ARM_REG_SP,sp),
                                  (UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,mask)):
                    uc.reg_write(reg,value)
                uc.emu_start(symbols[name]|1,stop,count=10000)
                assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
                assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
                return uc.reg_read(UC_ARM_REG_R0)
            assert invoke('tt_probe_completion_publish',direction)==1
            assert struct.unpack('<3I',uc.mem_read(events,12))==(1,2,2+direction)
            assert struct.unpack('<I',uc.mem_read(sub+direction*12+8,4))[0]==3
            assert invoke('tt_probe_event_next_arm',event,generation,mask=0)==(1 if current_epoch==2 else 3)
            record=struct.pack('<3I',1,2,2+direction)
            assert bytes(uc.mem_read(event,12))==record
            assert bytes(uc.mem_read(events+96,12))==record
            assert struct.unpack('<2I',uc.mem_read(events+112,8))==(1,0)
            claimed=bytes(uc.mem_read(0x20000000,0x4000))
            assert invoke('tt_probe_event_next_arm',event,generation,mask=0)==2
            assert bytes(uc.mem_read(event,12))==record
            assert bytes(uc.mem_read(0x20000000,0x4000))==claimed
            # Stale-epoch claims may resolve only for cancellation/retirement;
            # DISPATCH vs STALE above remains distinct, never grants I/O here.
            assert invoke('tt_probe_completion_resolve',event,out)==1
            assert bytes(uc.mem_read(out,8))==struct.pack('<2I',7,2)
            assert invoke('tt_probe_completion_retire',event,1)==1
            assert bytes(uc.mem_read(sub+direction*12,12))==bytes(12)
            assert bytes(uc.mem_read(events+96,12))==bytes(12)
            assert bytes(uc.mem_read(binding+direction*4,4))==bytes(4)
            assert bytes(uc.mem_read(event,12))==bytes(12)
    print('4 actual publish/claim/busy/resolve/retire chains passed')
