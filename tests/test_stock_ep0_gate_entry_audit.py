import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from audit_stock_ep0_gate_entries import audit,other_branch,move_wide


@pytest.mark.parametrize('first,second,target',[
    (0xe000,0,0x1004),(0xe7fe,0,0x1000),(0xd001,0,0x1006),
    (0xd1fe,0,0x1000),(0xb100,0,0x1004),(0xb9f8,0,0x1042),
    (0xb300,0,0x1044),(0xf000,0x8000,0x1004),
    (0xf43f,0xaffe,0x1000),(0xde00,0,None),(0xdf00,0,None)])
def test_branch_classes(first,second,target):
    assert other_branch(0x1000,first,second)==target


def test_stock_gate_entry_inventory():
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    result=audit(image)
    assert result['external_branch_candidates']==[
        {'address':a,'target':t,'entry':True} for a,t in (
            (0x100127ce,0x10011fd8),(0x100127e6,0x10011fd8),
            (0x10012e6a,0x10011f58),(0x10012f9e,0x10011f58),
            (0x10013204,0x10011f58))]
    assert result['literal_pointer_candidates']==[]
    assert not result['complete_producer_exclusion']
    assert len(result['wide_move_candidates'])==95
    assert {m['kind'] for m in result['wide_move_candidates']}=={'movw'}
    assert [(m['address'],m['immediate']) for m in result['wide_move_candidates']
        if 0x1f58<=m['immediate']<0x1fac or 0x1fd8<=m['immediate']<0x2024]==[
            (0x1000cbf6,0x2007),(0x1000cf44,0x2007)]
    with pytest.raises(ValueError):audit(image[:-1])


@pytest.mark.parametrize('kind',['movw','movt'])
@pytest.mark.parametrize('register',[0,7,12,14])
@pytest.mark.parametrize('immediate',[0,0x7ff,0x800,0x1001,0xf123,0xffff])
def test_move_wide_against_independent_decoder(kind,register,immediate):
    import struct
    from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
    from capstone.arm import ARM_OP_IMM
    first=(0xf240 if kind=='movw' else 0xf2c0)|(immediate>>12)|(((immediate>>11)&1)<<10)
    second=(((immediate>>8)&7)<<12)|(register<<8)|(immediate&255)
    instruction,=Cs(CS_ARCH_ARM,CS_MODE_THUMB).disasm(struct.pack('<HH',first,second),0x1000)
    assert instruction.mnemonic==kind
    decoder=Cs(CS_ARCH_ARM,CS_MODE_THUMB);decoder.detail=True
    instruction,=decoder.disasm(struct.pack('<HH',first,second),0x1000)
    assert instruction.operands[1].type==ARM_OP_IMM
    assert instruction.operands[1].imm==immediate
    assert move_wide(first,second)==dict(kind=kind,register=register,immediate=immediate)


def test_move_wide_rejects_nonencoding():
    for first,second in ((0,0),(0xf240,0x8000),(0xf2c0,0x0f00)):
        assert move_wide(first,second) is None


@pytest.mark.parametrize('entry,length',[(0x1000cbf6,12),(0x1000cf44,14)])
def test_low_half_matches_are_direct_call_arguments(entry,length):
    sys.path.insert(0,str(ROOT/'tests'))
    from test_reader_stock_mask import stock_bytes
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS
    from unicorn.arm_const import UC_ARM_REG_SP,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R6,UC_ARM_REG_PC
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_write(entry,stock_bytes()(entry,length))
    uc.reg_write(UC_ARM_REG_SP,0x10007000)
    uc.reg_write(UC_ARM_REG_R0,0x10006000)
    uc.reg_write(UC_ARM_REG_R6,0x10007008)
    uc.emu_start(entry|1,0x1000c980,count=16)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1000c980
    assert uc.reg_read(UC_ARM_REG_R0)==0x10006000
    assert uc.reg_read(UC_ARM_REG_R1)==0x2007
    assert uc.reg_read(UC_ARM_REG_R2)==0xb146
