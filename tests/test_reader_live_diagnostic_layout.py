"""Combined fit and root-guard execution with installed diagnostics retained."""
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_combined_root_lifetime import execute_integrated_guard
from completion_execution_harness import verify_completion
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *


def test_retained_diagnostics_reader_layout():
    builds=[]
    for _ in range(2):
        output=subprocess.check_output(['bash',str(ROOT/'tools/build_ahb_state_probe.sh'),
                                        '--with-live-diagnostics'],text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first,second=builds
    for name,size in (('ahb-code.bin',2960),('reader-code.bin',852),
                      ('ahb-state.bin',1328),('ahb-experimental-code.bin',2866)):
        assert (first/name).read_bytes()==(second/name).read_bytes()
        assert (first/name).stat().st_size==size
    symbols={v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(first/'ahb-state.elf')],text=True).splitlines() if len(v:=row.split())==3}
    layout=(first/'ahb-layout.txt').read_text()
    code_start=int(re.search(r'\.ahb_code\s+PROGBITS\s+([0-9a-f]+)',layout)[1],16)
    assert symbols['phase3_monitor']==0x200022c8
    assert symbols['tt_probe_state']==0x200024b4
    assert code_start>=0x200020a4+1328 and code_start+2866<=0x20004000
    assert 'There are no relocations' in layout
    assert not subprocess.check_output(['llvm-nm','-u',str(first/'ahb-state.elf')],text=True).strip()
    # Monitor plus its veneer occupy the region previously used by reader state.
    state=(first/'ahb-state.bin').read_bytes()
    assert state[:548]==b'TTB3'+bytes(544)
    assert state[548:1040]!=bytes(492)
    assert state[1040:]==bytes(288)
    for mask in (0,1):
        execute_integrated_guard(first,symbols,mask,None,0,code_start)
        execute_integrated_guard(first,symbols,mask,2,16,code_start)
    execute_diagnostics(first,symbols,code_start)
    print(f'AHB reader code={code_start:08x}..{code_start+2866:08x}; near headroom=340')


def test_retained_diagnostics_completion_layout():
    builds=[]
    for _ in range(2):
        output=subprocess.check_output(['bash',str(ROOT/'tools/build_ahb_state_probe.sh'),
                                        '--with-live-diagnostics-completion'],text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first,second=builds
    for path in first.glob('*.bin'):
        assert path.read_bytes()==(second/path.name).read_bytes(),path.name
    symbols={v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(first/'ahb-state.elf')],text=True).splitlines() if len(v:=row.split())==3}
    layout=(first/'ahb-layout.txt').read_text()
    def section(name):
        match=re.search(r'\.'+name+r'\s+PROGBITS\s+([0-9a-f]+)\s+[0-9a-f]+\s+([0-9a-f]+)',layout)
        return int(match[1],16),int(match[2],16)
    assert section('payload')==(0x1001731c,3076)
    assert section('completion_code')==(0x10089c84,618)
    assert section('event_router')==(0x20003fa0,16)
    assert symbols['tt_probe_completion_publish']==section('completion_code')[0]
    assert 0x1001731c<=symbols['tt_probe_root_intercept']<0x10018000
    assert symbols['phase3_monitor']==0x200022c8
    assert 'There are no relocations' in layout
    assert not subprocess.check_output(['llvm-nm','-u',str(first/'ahb-state.elf')],text=True).strip()
    execute_diagnostics(first,symbols,section('ahb_code')[0])
    verify_completion(first,symbols)
    for mask in (0,1):
        execute_integrated_guard(first,symbols,mask,2,16,section('ahb_code')[0])


def execute_diagnostics(build,symbols,code_start):
    """Run actual combined code; preserve all AHB code/reader state."""
    cases=[]
    for command,indices,length in ((0x2c,(0,137,260,2006,2007),12),
                                   (0x2d,(0,127,128,600,601),12),
                                   (0x29,(0,1),36)):
        for index in indices:
            cases.append((command,index,length,1,0xc0))
        for malformed in ((length-1,1,0xc0),(length+1,1,0xc0),
                          (length,2,0xc0),(length,1,0x40)):
            cases.append((command,0,*malformed))
    cases.append((1,42,64,1,0xc0))
    for mask in (0,1):
        for command,index,length,phase,direction in cases:
            uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
            for base,size in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
                uc.mem_map(base,size)
            for address,name in ((0x1001731c,'ahb-code.bin'),(0x10089930,'reader-code.bin'),
                                  (0x200020a4,'ahb-state.bin'),(code_start,'ahb-experimental-code.bin')):
                uc.mem_write(address,(build/name).read_bytes())
            metadata=struct.pack('<8I',0x10008a0c,512,0,16,0,0,16,16)
            uc.mem_write(0x10003fcc,metadata)
            admitted = phase==1 and direction==0xc0 and (
                command==1 or command in (0x2c,0x2d) and length==12 and index<(2007 if command==0x2c else 601)
                or command==0x29 and index==0 and length==36)
            expected=None
            if admitted:
                if command==1:
                    expected=bytes.fromhex('54544d31010100002a00040050494e47955d9243')
                elif command==0x29:
                    expected=b'DTX1'+metadata
                elif command==0x2c:
                    expected=b'AHW1'+struct.pack('<I',index)+bytes(uc.mem_read(0x200020a4+index*4,4))
                else:
                    address=0x10004368+index*4 if index<128 else 0x10006940+(index-128)*4
                    uc.mem_write(address,struct.pack('<I',0xdeadbeef))
                    expected=b'SWV1'+struct.pack('<II',index,0xdeadbeef)
            before=bytes(uc.mem_read(0x20000000,0x4000))
            out,actual,sp,stop=0x10002001,0x10002100,0x10006000,0x10001000
            uc.mem_write(out-1,b'\xa5'*66)
            uc.mem_write(actual,b'\xef\xbe')
            uc.mem_write(sp,struct.pack('<I',phase))
            def write(machine,access,address,size,value,user):
                assert any(lo<=address and address+size<=hi for lo,hi in
                           ((out,out+64),(actual,actual+2),(sp-256,sp)))
            uc.hook_add(UC_HOOK_MEM_WRITE,write)
            for reg,value in ((UC_ARM_REG_R0,command<<16|0x6900|direction),
                              (UC_ARM_REG_R1,length<<16|index),(UC_ARM_REG_R2,out),
                              (UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),
                              (UC_ARM_REG_LR,stop|1),(UC_ARM_REG_PRIMASK,mask)):
                uc.reg_write(reg,value)
            entry=symbols['phase3_monitor' if command==1 else 'phase6_bridge']
            uc.emu_start(entry|1,stop,count=10000)
            assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
            assert uc.reg_read(UC_ARM_REG_R0)==int(admitted)
            assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
            assert bytes(uc.mem_read(0x20000000,0x4000))==before
            assert bytes(uc.mem_read(out-1,1))==bytes(uc.mem_read(out+64,1))==b'\xa5'
            if admitted:
                assert bytes(uc.mem_read(actual,2))==struct.pack('<H',len(expected))
                assert bytes(uc.mem_read(out,64))==expected+b'\xa5'*(64-len(expected))
            else:
                assert bytes(uc.mem_read(actual,2))==b'\xef\xbe'
                assert bytes(uc.mem_read(out,64))==b'\xa5'*64
    print(f'{len(cases)*2} combined diagnostic execution cases passed')
