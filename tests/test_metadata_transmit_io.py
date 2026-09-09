import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_PRIMASK
ROOT=Path(__file__).resolve().parents[1]
READS=[0x400061ac,0x400061b0,0x400061b4,0x400061b8,0x400061bc,0x10005b0c,0x10005b10,0x2000c84c]
WRITES=dict(zip([0x2000d020+4*i for i in range(8)],[1,0x148080,0x10005a2e,0x10006000,0x10006000,0x10006000,0x10006000,0]))
WRITES.update({0x2000c848:0x2000d020,0x2000c84c:0x5a5a5a1a,0x400061b0:0x10000})

@pytest.fixture(scope='module')
def callbacks(tmp_path_factory):
    d=tmp_path_factory.mktemp('fixed-io');results=[]
    for name in ['one','two']:
        obj,elf,binary=(d/(name+s) for s in ['.o','.elf','.bin'])
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-Oz',
            '-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access','-fstack-usage',
            '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_transmit_io_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-transmit-io-probe.ld'),str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','-O','binary',str(elf),str(binary)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['llvm-nm',str(elf)],text=True).splitlines() if len(l.split())==3}
        results.append((binary.read_bytes(),symbols,(d/(name+'.su')).read_text()))
    assert results[0]==results[1]
    assert len(results[0][0])==348
    assert [int(line.split('\t')[1]) for line in results[0][2].splitlines()]==[8,16,0,0]
    print('fixed IO bytes',len(results[0][0]),'frames',results[0][2])
    return results[0][:2]

def run(callbacks,function,address,value=0,mask=1,context=0x100059c4):
    code,symbols=callbacks;uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for base,size in [(0x1402d000,0x3000),(0x10000000,0x10000),(0x2000c000,0x2000),(0x40006000,0x1000)]:uc.mem_map(base,size)
    uc.mem_write(0x1402dd00,code)
    for a in READS+[0x10000008]:uc.mem_write(a,struct.pack('<I',0x12345678))
    accesses=[]
    def access(machine,kind,a,size,v,user):
        if 0x10006000<=a<0x10007000:return # private callback stack
        if 0x1402d000<=a<0x14030000:return # constants/table
        accesses.append((kind,a,size,v))
    uc.hook_add(UC_HOOK_MEM_READ,access);uc.hook_add(UC_HOOK_MEM_WRITE,access)
    for reg,v in [(UC_ARM_REG_R0,context),(UC_ARM_REG_R1,address),(UC_ARM_REG_R2,value),
        (UC_ARM_REG_SP,0x10006800),(UC_ARM_REG_LR,0x10001001),(UC_ARM_REG_PRIMASK,mask)]:uc.reg_write(reg,v)
    uc.emu_start(symbols[function]|1,0x10001000,count=300)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10001000 and uc.reg_read(UC_ARM_REG_SP)==0x10006800
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    return uc.reg_read(UC_ARM_REG_R0),accesses

@pytest.mark.parametrize('address',READS)
def test_reads(callbacks,address):
    value,accesses=run(callbacks,'tt_metadata_io_read',address)
    assert value==0x12345678 and len(accesses)==1 and accesses[0][1:3]==(address,4)

@pytest.mark.parametrize('address,value',list(WRITES.items()))
def test_writes(callbacks,address,value):
    result,accesses=run(callbacks,'tt_metadata_io_write',address,value)
    assert result==1 and len(accesses)==1 and accesses[0][1:]==(address,4,value)
    # Invalid dTD/PRIME values; overlay rejects either bit being re-enabled.
    invalid=value|0xc0 if address==0x2000c84c else value^1
    result,accesses=run(callbacks,'tt_metadata_io_write',address,invalid)
    assert result==0 and not accesses

@pytest.mark.parametrize('mode',['mask','context','address'])
@pytest.mark.parametrize('function',['tt_metadata_io_read','tt_metadata_io_write'])
def test_reject(callbacks,mode,function):
    for a in [0,0xffffffff,0x400061b1,0x400061ac,0x2000d01c] if mode=='address' else [0x400061b0]:
        if mode=='address' and function.endswith('read') and a in READS:continue
        result,accesses=run(callbacks,function,a,0x10000,mask=int(mode!='mask'),context=0 if mode=='context' else 0x100059c4)
        assert result==(0xffffffff if function.endswith('read') else 0) and not accesses

def test_clock(callbacks):
    value,accesses=run(callbacks,'tt_metadata_io_now',0)
    assert value==0x12345678 and len(accesses)==1 and accesses[0][1:3]==(0x10000008,4)
    for mask,context in [(0,0x100059c4),(1,0)]:
        value,accesses=run(callbacks,'tt_metadata_io_now',0,mask=mask,context=context)
        assert value==0xffffffff and not accesses
