"""Execute saved deterministic AHB monitor candidate; no device access."""
import hashlib
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
from amplifi_loader_elements import parse_primary_elements
from amplifi_firmware import validate_image
from package_ahb_bridge_probe import package
from ahb_bridge_command_harness import verify_commands

BUILD = ROOT / 'evidence/derived/firmware/phase6/ahb-monitor-candidate-v2-20260831/build1'


@pytest.mark.parametrize('command,sequence,expected', [
    (1,42,'54544d31010100002a00040050494e47955d9243'),
    (2,3,'54544d310102000003000c007f00000040003000420e0000a4d7b2be'),
    (255,9,'54544d3101ff030009000000b126c17b'),
])
def test_packaged_monitor_executes_from_ahb(command, sequence, expected):
    data = (BUILD / 'image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(data).hexdigest() == 'b9ae485d95798da871e8c59ab999e0aee0f52ac937632ee2c2ead71607e7fe4c'
    validate_image(data)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    for base,size in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
        uc.mem_map(base,size)
    for element in parse_primary_elements(data):
        uc.mem_write(element.destination, data[element.data_offset:element.data_end])
    symbols = {v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(BUILD/'relocated.elf')],text=True).splitlines() if len(v:=row.split())==3}
    assert symbols['phase3_monitor'] == 0x200022c8
    out,actual,sp,stop = 0x10006000,0x10006100,0x10007000,0x10001000
    uc.mem_write(sp,struct.pack('<I',1))
    uc.mem_write(out,b'\xa5'*64)
    visited = set()
    def code(machine,address,size,user):
        if 0x200022c8 <= address < 0x200022c8+492: visited.add('ahb')
        if 0x1001731c <= address < 0x10018000: visited.add('near')
    def write(machine,access,address,size,value,user):
        assert any(lo<=address and address+size<=hi for lo,hi in
                   ((out,out+64),(actual,actual+2),(sp-128,sp)))
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for reg,value in ((UC_ARM_REG_R0,command<<16|0x69c0),(UC_ARM_REG_R1,64<<16|sequence),
                      (UC_ARM_REG_R2,out),(UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(reg,value)
    uc.emu_start(symbols['phase3_monitor']|1,stop,count=10000)
    response=bytes.fromhex(expected)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==1 and visited=={'ahb','near'}
    assert bytes(uc.mem_read(actual,2))==struct.pack('<H',len(response))
    assert bytes(uc.mem_read(out,len(response)))==response


def test_monitor_extent_rejection():
    base=(ROOT/'evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin').read_bytes()
    parts=[(BUILD/name).read_bytes() for name in ('hook-relocated.bin','near.bin','state.bin')]
    for code in (b'',bytes(0x20004000-0x200022c8+1)):
        with pytest.raises(ValueError,match='AHB monitor extent'):
            package(base,*parts,ahb_monitor=code)


def test_candidate_update_failure_retry_and_current_runtime_rollback():
    image=(BUILD/'image-00-decoded.bin').read_bytes()
    prior=(ROOT/'evidence/derived/firmware/phase6/ahw-dtx-service-relocated-20260831/build1/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(prior).hexdigest() == 'a131b3625729c5b84e420720719b27d07086711ec797db7b1a56796ca2b7d772'
    symbols={v[2]:int(v[0],16)&~1 for row in subprocess.check_output(
        ['llvm-nm',str(BUILD/'relocated.elf')],text=True).splitlines() if len(v:=row.split())==3}
    verify_commands(image,symbols['phase6_bridge'],prior,ahb_word=True,dsp_tx=True,
                    service_word=True,monitor_entry=symbols['phase3_monitor'])
