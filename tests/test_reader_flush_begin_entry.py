"""Five-argument alignment shim: exact bytes and conditional stack model."""
import struct
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target


def build(directory):
    directory.mkdir()
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
        '-c',str(ROOT/'tests/reader_flush_begin_entry.S'),'-o',str(directory/'entry.o')],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reader-flush-begin-entry-probe.ld'),
        str(directory/'entry.o'),'-o',str(directory/'probe.elf')],check=True)
    subprocess.run(['llvm-objcopy','--dump-section',f'.probe={directory/"probe.bin"}',
        str(directory/'probe.elf')],check=True)
    return directory


def test_five_argument_shim_bytes(tmp_path):
    one,two=build(tmp_path/'one'),build(tmp_path/'two')
    code=(one/'probe.bin').read_bytes()
    assert code==(two/'probe.bin').read_bytes()
    print('entry size:',len(code),'bytes:',code.hex())
    assert code[:12]==bytes.fromhex('10 b5 6c 46 ec 46 2c f0 07 0c e5 46')
    assert code[12:22]==bytes.fromhex('82 b0 d4 f8 08 c0 cd f8 00 c0')
    assert branch_target(0x20003f22,*struct.unpack('<HH',code[22:26]))==0x20003e8c
    assert code[26:]==bytes.fromhex('a5 46 10 bd')


def test_stack_forwarding_and_restoration_model():
    for original_sp in (0x10004e1c,0x10004e18):
        memory={original_sp:0x13579bdf,original_sp+4:0x2468ace0}
        memory[original_sp-8]=0xabcdef00 # saved R4
        memory[original_sp-4]=0x1001283f # saved LR
        anchor=original_sp-8
        outgoing=(anchor&~7)-8
        memory[outgoing]=memory[anchor+8]
        assert outgoing%8==0
        assert memory[outgoing]==0x13579bdf
        assert original_sp-outgoing in (16,20)
        assert outgoing+8<=anchor
        assert memory[anchor]==0xabcdef00 and memory[anchor+4]==0x1001283f
        restored_sp=anchor+8
        assert restored_sp==original_sp
        assert memory[original_sp]==0x13579bdf and memory[original_sp+4]==0x2468ace0
