import struct
import subprocess
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tests'))
from test_reader_cancel_combined import combined


@pytest.fixture(scope='module', params=['isolated', 'ram-combined'])
def code(tmp_path_factory, request):
    directory=tmp_path_factory.mktemp('flash-metadata')
    def build(name):
        obj,elf,binary=(directory/(name+suffix) for suffix in ('.o','.elf','.bin'))
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
            '-mthumb','-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
            '-mno-unaligned-access','-c',str(ROOT/'tests/flash_metadata_arm_probe.c'),
            '-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/flash-metadata-probe.ld'),
                        str(obj),'-o',str(elf)],check=True)
        subprocess.run(['llvm-objcopy','--dump-section',f'.probe={binary}',str(elf)],check=True)
        return binary.read_bytes()
    first=build('one')
    assert first==build('two')
    assert len(first)<=532
    print(f'metadata probe code={len(first)}')
    if request.param == 'ram-combined':
        directory = combined('--with-ram-flash-metadata')
        assert (directory/'flash-metadata.bin').read_bytes() == first
        return 0x20003f2c, first
    return 0x2000d480, first


@pytest.mark.parametrize('length',[0,19,20,21,0xffffffff])
@pytest.mark.parametrize('null',[False,True])
def test_exact_snapshot_or_no_access(code,length,null):
    entry, binary = code
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x10000)
    uc.mem_map(entry & ~0xfff,0x1000)
    uc.mem_write(entry,binary)
    uc.mem_write(0x10007aa0,bytes.fromhex('ef40135500000800'))
    uc.mem_write(0x10007a60,b'\x01')
    uc.mem_write(0x10007a9c,struct.pack('<I',0xdeadbeef))
    out=0x10002001 # deliberately unaligned private output
    uc.mem_write(out-1,b'\xa5'*22)
    reads,writes=[],[]
    def memory(machine,access,address,size,value,user):
        if access==UC_MEM_READ:
            reads.append((address,size))
        else:
            assert (out<=address and address+size<=out+20 or
                    0x10005ff8<=address and address+size<=0x10006000)
            writes.append((address,size))
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,memory)
    uc.reg_write(UC_ARM_REG_R0,0 if null else out)
    uc.reg_write(UC_ARM_REG_R1,length)
    uc.reg_write(UC_ARM_REG_SP,0x10006000)
    uc.reg_write(UC_ARM_REG_LR,0x10000001)
    uc.emu_start(entry|1,0x10000000,count=500)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10000000
    assert uc.reg_read(UC_ARM_REG_SP)==0x10006000
    admitted=length==20 and not null
    assert uc.reg_read(UC_ARM_REG_R0)==(20 if admitted else 0)
    # Ignore PC-relative literal reads in the probe code itself.
    sources=[(a,s) for a,s in reads if a<0x20000000 and not 0x10005ff8<=a<0x10006000]
    if admitted:
        assert sources==[(0x10007aa0,1),(0x10007aa1,1),(0x10007aa2,1),
                         (0x10007aa4,4),(0x10007a60,1),(0x10007a9c,4)]
        assert bytes(uc.mem_read(out,20))==b'FLS1'+bytes.fromhex('ef401300')+struct.pack('<III',0x80000,1,0xdeadbeef)
        assert writes
    else:
        assert not sources and not writes
    assert uc.mem_read(out-1,1)==b'\xa5' and uc.mem_read(out+20,1)==b'\xa5'
