"""Actual stock prologue/event-5 tail with proposed reservation; wait is stubbed.

No general descendant-stack bound or stock hook activation is claimed.
"""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R4,UC_ARM_REG_SP,UC_ARM_REG_LR
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_stock_mask import stock_bytes


@pytest.fixture(scope='module')
def wrapper():
    return (combined('--with-completion-retire-task')/'event-frame.bin').read_bytes()


@pytest.mark.parametrize('wrapped',[False,True])
def test_stock_noop_loop_private_record_separation(wrapper,wrapped):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000); uc.mem_map(0x10080000,0x10000)
    uc.mem_map(0x20003000,0x1000)
    uc.mem_write(0x10012800,raw(0x10012800,0x770))
    uc.mem_write(0x200039ac,wrapper)
    uc.mem_write(0x1008446a,bytes.fromhex('7047'))  # only stock wait is stubbed
    def put(address,value): uc.mem_write(address,struct.pack('<I',value))
    def word(address): return struct.unpack('<I',uc.mem_read(address,4))[0]
    mailbox=struct.unpack('<I',raw(0x10012a9c,4))[0]
    assert mailbox==0x10004b58
    put(mailbox,5); put(0x10004b68,1)
    record,initial_sp,original_lr=0x10004e5c,0x10004e6c,0x10000001
    sentinel=bytes.fromhex('deadc0deabad1deafacefeed')
    uc.mem_write(record,sentinel)
    uc.reg_write(UC_ARM_REG_SP,initial_sp)
    uc.reg_write(UC_ARM_REG_LR,original_lr)
    uc.reg_write(UC_ARM_REG_R0,0x100059c4)
    uc.reg_write(UC_ARM_REG_R4,0x44444444)
    waits=[]; writes=[]
    expected_sp=initial_sp-64-(16 if wrapped else 0)
    def write(machine,access,address,size,value,user):
        writes.append((address,size))
        if wrapped:
            assert address+size<=record or address>=record+12
    def code(machine,address,size,user):
        if address==0x1008446a:
            assert machine.reg_read(UC_ARM_REG_SP)==expected_sp
            assert machine.reg_read(UC_ARM_REG_R4)==0x100059c4
            if wrapped:
                assert bytes(machine.mem_read(record,12))==sentinel
                assert word(record+12)==original_lr
            waits.append(word(0x10004b68))
            if len(waits)==3: machine.emu_stop()
            else: put(0x10004b68,1)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.hook_add(UC_HOOK_CODE,code)
    uc.emu_start(0x200039ad if wrapped else 0x10012801,0,count=500)
    assert waits==[1,0,0]  # real event-5/common-tail clears busy each iteration
    assert uc.reg_read(UC_ARM_REG_SP)==expected_sp
    assert (0x10004b68,4) in writes
    if wrapped:
        assert bytes(uc.mem_read(record,12))==sentinel
    else:
        # Without reservation, this proposed record overlaps stock saved regs.
        assert bytes(uc.mem_read(record,12))!=sentinel
