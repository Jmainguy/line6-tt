"""Stock SD descriptor construction for relocated bridge buffer; modeled reset."""
import struct
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes


def test_one_sector_uses_exact_relocated_pointer():
    raw = stock_bytes()
    uc = Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x40004000,0x1000)
    uc.mem_write(0x1000c890,raw(0x1000c890,0x88))
    uc.mem_write(0x100002e4,b'\xa5'*24)
    sp,stop = 0x10006000,0x10001000
    mmio = []
    def memory(machine,access,address,size,value,user):
        if access == UC_MEM_READ:
            if address == 0x40004000:
                # Model reset-bit completion only; no SD DMA is executed.
                machine.mem_write(address,bytes(4))
        else:
            assert (sp-32 <= address and address+size <= sp or
                    0x100002e8 <= address and address+size <= 0x100002f8 or
                    address in (0x40004000,0x40004088) and size==4)
            if address >= 0x40000000:
                mmio.append((address,value))
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory)
    for reg,value in ((UC_ARM_REG_R0,0x200020c8),(UC_ARM_REG_R1,512),
                      (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(reg,value)
    uc.emu_start(0x1000c891,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_R0)==0
    assert uc.reg_read(UC_ARM_REG_SP)==sp
    assert struct.unpack('<4I',uc.mem_read(0x100002e8,16)) == (0x8000001c,512,0x200020c8,0x100002f8)
    assert mmio == [(0x40004000,6),(0x40004088,0x100002e8)]
    assert bytes(uc.mem_read(0x100002e4,4)) == bytes(uc.mem_read(0x100002f8,4)) == b'\xa5'*4
