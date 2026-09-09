"""Producer-side publication integration; transmit-side consumption is absent."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_LR,
    UC_ARM_REG_PRIMASK)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from test_reader_cancel_combined import combined
from test_metadata_late_setup import CONTEXT, OUT, EPOCH, PENDING, START, END, PRIME, STALL

PUBLICATION, COMMIT = 0x20003ff8, 0x10017f24


@pytest.fixture(scope='module')
def publication_image():
    base = combined('--with-ram-metadata-hook')
    one = combined('--with-ram-metadata-publication')
    two = combined('--with-ram-metadata-publication')
    assert {p.name for p in one.glob('*.bin')} == {p.name for p in base.glob('*.bin')} | {
        'metadata-commit.bin', 'metadata-publication.bin'}
    assert {p.name for p in base.glob('*.bin') if p.read_bytes() != (one/p.name).read_bytes()} == {
        'metadata-guard.bin', 'metadata-result.bin', 'metadata-lower.bin'}
    for p in one.glob('*.bin'):
        assert p.read_bytes() == (two/p.name).read_bytes(), p.name
    assert (one/'metadata-publication.bin').read_bytes() == bytes(8)
    sections = []
    for address, name, size in [(0x1000b97c, 'ahb-hook.bin',4),
        (0x1001731c,'ahb-code.bin',3078), (0x20002400,'ahb-experimental-code.bin',4490),
        (0x10089ef0,'metadata-adapter.bin',134), (0x10089f78,'metadata-entry.bin',54),
        (0x10089fb0,'metadata-branch.bin',20), (0x20003f2c,'flash-metadata.bin',108),
        (0x20003f98,'metadata-lower.bin',76), (0x2000d6b8,'metadata-guard.bin',256),
        (0x10089fc4,'metadata-result.bin',54), (COMMIT,'metadata-commit.bin',108),
        (PUBLICATION,'metadata-publication.bin',8)]:
        data = (one/name).read_bytes()
        assert len(data) == size
        sections.append((address,data))
    return sections


@pytest.mark.parametrize('alignment',[0,4])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('scenario',['valid','duplicate','stale','pending-before',
                                   'pending-during','pending-after'])
def test_producer_identity(publication_image,alignment,mask,scenario):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    for page in (0x10089000,0x20002000,0x20003000,0x2000d000,0x40006000): uc.mem_map(page,0x1000)
    raw=stock_bytes()
    for address,size in [(START,END-START),(0x10012f70,0x90),(0x1000b8fc,0xcc),(0x100127c8,0x38)]:
        uc.mem_write(address,raw(address,size))
    for address,data in publication_image: uc.mem_write(address,data)
    setup0,setup1=0x002a69c0,20<<16
    uc.mem_write(CONTEXT+0x128,struct.pack('<II',setup0,setup1))
    uc.mem_write(CONTEXT+0x150,struct.pack('<I',0x10004000))
    uc.mem_write(0x10004038,struct.pack('<I',0x1000b8fd))
    uc.mem_write(EPOCH,struct.pack('<4I',9,8 if scenario=='stale' else 9,setup0,setup1))
    old_generation=9 if scenario=='duplicate' else 7
    uc.mem_write(PUBLICATION,struct.pack('<II',old_generation,1))
    uc.mem_write(PENDING,struct.pack('<I',int(scenario=='pending-before')))
    uc.mem_write(OUT,b'\xa5'*20)
    uc.mem_write(0x10007aa0,bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60,b'\x01')
    uc.mem_write(0x10007a9c,struct.pack('<I',0xdeadbeef))
    calls,commits,injected=[],[],[]
    sp=0x10007000+alignment
    def instruction(machine,address,size,user):
        if address==0x20003f2c:
            assert bytes(machine.mem_read(PUBLICATION+4,4))==bytes(4)
            if scenario=='pending-during':
                assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
                machine.mem_write(PENDING,struct.pack('<I',1));injected.append(address)
        if address==COMMIT:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
            assert machine.reg_read(UC_ARM_REG_R0)==9
            commits.append(address)
        if address==0x1000b9a8 and scenario=='pending-after':
            machine.mem_write(PENDING,struct.pack('<I',1));injected.append(address)
        if address not in (PRIME,STALL): return
        if address==PRIME:
            assert machine.reg_read(UC_ARM_REG_R2)==OUT
            assert machine.reg_read(UC_ARM_REG_R3)==20
            machine.reg_write(UC_ARM_REG_R0,20)
        calls.append(address)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def writes(machine,access,address,size,value,user):
        if PUBLICATION<=address<PUBLICATION+8:
            assert size==4 and machine.reg_read(UC_ARM_REG_PRIMASK)==1
        else:
            assert (sp-196<=address and address+size<=sp+24 or
                    OUT<=address and address+size<=OUT+20 or
                    CONTEXT+0x118<=address and address+size<=CONTEXT+0x126)
    uc.hook_add(UC_HOOK_CODE,instruction);uc.hook_add(UC_HOOK_MEM_WRITE,writes)
    for register,value in [(UC_ARM_REG_R4,CONTEXT),(UC_ARM_REG_R3,0x10012f71),
                           (UC_ARM_REG_SP,sp),(UC_ARM_REG_PRIMASK,mask)]: uc.reg_write(register,value)
    uc.emu_start(START|1,END,count=1500)
    assert uc.reg_read(UC_ARM_REG_PC)==END and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask and commits==[COMMIT]
    success=scenario in ('valid','pending-after')
    assert calls==([PRIME] if success else [STALL])
    assert bytes(uc.mem_read(PUBLICATION,8))==struct.pack('<II',9 if success else old_generation,int(success))
    assert len(injected)==int(scenario in ('pending-during','pending-after'))
    # Late pending-after still transmits: prime-side take is NOT installed yet.
    assert bytes(uc.mem_read(CONTEXT+0x124,2))==bytes(2)
