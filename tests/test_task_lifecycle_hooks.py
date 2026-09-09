"""Instruction-level task hook transport; no deployment or handler proof."""
import struct
import sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
sys.path.insert(0,str(ROOT/'tests'))
from build_task_lifecycle_hooks import hooks,branch
from test_reader_stock_mask import stock_bytes


def test_actual_constructor_load_and_hook_jumps():
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    frame,loop,tail=0x200039ac,0x10017eb4,0x1402ffbc
    patches=hooks(image,frame,loop,tail)
    assert hooks(image,frame,loop,tail)==patches
    assert {a:len(b) for a,b in patches.items()}=={0x10013068:4,0x1001280c:6,0x10012f64:8}
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS);uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x1402f000,0x1000)
    raw=stock_bytes()
    uc.mem_write(0x10013014,raw(0x10013014,0x5c))
    for a,data in patches.items():uc.mem_write(a,data)
    uc.reg_write(UC_ARM_REG_SP,0x10007000);uc.reg_write(UC_ARM_REG_R5,0x100059c4)
    uc.emu_start(0x10013015,0x10009328,count=20)
    assert uc.reg_read(UC_ARM_REG_R0)==frame|1
    assert uc.reg_read(UC_ARM_REG_R1)==0x50 and uc.reg_read(UC_ARM_REG_R3)==0x300
    assert bytes(uc.mem_read(0x10007000,4))==struct.pack('<I',0x100059c4)
    for site,target in ((0x1001280c,loop),(0x10012f64,tail)):
        seeds={UC_ARM_REG_R0:11,UC_ARM_REG_R1:22,UC_ARM_REG_R2:33,UC_ARM_REG_R3:44,
               UC_ARM_REG_R4:0x100059c4,UC_ARM_REG_R12:1212,UC_ARM_REG_LR:0x10000001,
               UC_ARM_REG_SP:0x10004e1c}
        for r,v in seeds.items():uc.reg_write(r,v)
        uc.emu_start(site|1,target,count=10)
        assert uc.reg_read(UC_ARM_REG_PC)==target
        assert all(uc.reg_read(r)==v for r,v in seeds.items())


@pytest.mark.parametrize('source,target',[(0x1001280c,0x1402ffbc),(0x1001280c,0x10017eb5)])
def test_direct_branch_rejects_unreachable_or_odd(source,target):
    with pytest.raises(ValueError):branch(source,target)


def test_hook_scope_rejections():
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    with pytest.raises(ValueError):hooks(image+b'\0',0x200039ac,0x10017eb4,0x1402ffbc)
    for args in ((0x20004000,0x10017eb4,0x1402ffbc),(0x200039ac,0x10018000,0x1402ffbc),
                 (0x200039ac,0x10017eb4,0x14030000)):
        with pytest.raises(ValueError):hooks(image,*args)
