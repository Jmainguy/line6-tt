"""Actual two stock entry patches; stops before descriptor mutation on admission.

This proves a local veto, not exclusion after releasing the guard. No TT I/O.
"""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

ROOT=Path(__file__).resolve().parents[1]
SECTIONS={'receive_gate_patch':0x10011f5a,'transmit_gate_patch':0x10011fda,
          'stock_owner_veneer':0x10017ff8,'stock_owner_gate':0x1402f200,
          'receive_return_patch':0x10011fa8,'transmit_return_patch':0x1001201e}

@pytest.fixture(scope='module')
def gate(tmp_path_factory):
    directory=tmp_path_factory.mktemp('stock-owner-gate')
    builds=[]
    for name in ('first','second'):
        obj,elf=directory/(name+'.o'),directory/(name+'.elf')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-c',str(ROOT/'tests/metadata_stock_owner_gate.S'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-stock-owner-gate.ld'),
            str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        chunks={}
        for section,address in SECTIONS.items():
            binary=directory/(name+'-'+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[address]=binary.read_bytes()
        builds.append(chunks)
    assert builds[0]==builds[1]
    return builds[0]

@pytest.mark.parametrize('entry',[0x10011f58,0x10011fd8])
@pytest.mark.parametrize('endpoint',[0,3,0x80,0x83,0x88,0x90])
@pytest.mark.parametrize('owner',[(0,0,0,0),(1,9,1,0),(1,9,2,0),(1,9,3,0),
                                   (0,0,0,1),(1,0,0,0),(0,9,0,0)])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('takeover',[0,1,2,3,4])
def test_stock_entry_owner_veto(gate,entry,endpoint,owner,mask,takeover):
    raw=stock_bytes()
    assert raw(entry,6)==bytes.fromhex('f8b511f0800f')
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x1402f000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_map(0x2000d000,0x1000)
    uc.mem_write(0x2000d48c,struct.pack('<I',takeover))
    uc.mem_write(entry,raw(entry,6))
    for a,data in gate.items(): uc.mem_write(a,data)
    words=[0,0,0,*owner[:3],7,owner[3]]
    uc.mem_write(0x20003cac,struct.pack('<8I',*words))
    sp,stop=0x10004e20,0x10001020
    seeds={UC_ARM_REG_R0:0x100059c4,UC_ARM_REG_R1:endpoint,UC_ARM_REG_R2:0x10005a2e,
           UC_ARM_REG_R3:20,UC_ARM_REG_R4:0x4444,UC_ARM_REG_R5:0x5555,
           UC_ARM_REG_R6:0x6666,UC_ARM_REG_R7:0x7777,UC_ARM_REG_R12:0x12345678}
    for reg,value in seeds.items():uc.reg_write(reg,value)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.reg_write(UC_ARM_REG_XPSR,uc.reg_read(UC_ARM_REG_XPSR)|0x38000000)
    reached=[]
    def instruction(m,address,size,user):
        if address in (entry+6,stop):
            reached.append(address);m.emu_stop()
    def write(m,access,address,size,value,user):
        assert sp-48<=address and address+size<=sp or address==0x2000d4cc
        if address==0x2000d4cc:assert m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.emu_start(entry|1,0,count=200)
    denied=((endpoint&7)==0 and takeover!=0) or ((endpoint&0x87)==0x80 and any(owner))
    assert reached==[stop if denied else entry+6]
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_SP)==sp-(0 if denied else 24)
    for reg,value in seeds.items():
        assert uc.reg_read(reg)==(0 if denied and reg==UC_ARM_REG_R0 else value)
    if not denied:
        assert bool(uc.reg_read(UC_ARM_REG_XPSR)&(1<<30))==(not bool(endpoint&0x80))
        assert uc.reg_read(UC_ARM_REG_XPSR)&0x38000000==0x38000000
    assert bytes(uc.mem_read(0x20003cac,32))==struct.pack('<8I',*words)
    assert struct.unpack('<I',uc.mem_read(0x2000d4cc,4))[0]==int(not denied and (endpoint&7)==0)
    if not denied:
        # Resume at the actual stock epilogue with the wrapper's documented
        # r4=endpoint, r7=result. Its saved caller frame is from the real entry.
        epilogue=0x10011fa8 if entry==0x10011f58 else 0x1001201e
        assert raw(epilogue,4)==bytes.fromhex('3846f8bd')
        uc.reg_write(UC_ARM_REG_R4,endpoint);uc.reg_write(UC_ARM_REG_R7,20)
        reached.clear();uc.emu_start(epilogue|1,0,count=200)
        assert reached==[stop] and uc.reg_read(UC_ARM_REG_R0)==20
        assert uc.reg_read(UC_ARM_REG_SP)==sp
        assert struct.unpack('<I',uc.mem_read(0x2000d4cc,4))[0]==0
