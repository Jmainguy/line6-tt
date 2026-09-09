"""Offline hook layout plus ABI model; does not prove live transfer safety."""
import re
import struct
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target


def test_vendor_hook_combined():
    builds=[]
    for _ in range(2):
        output=subprocess.check_output(['bash',str(ROOT/'tools/build_ahb_state_probe.sh'),
                                        '--with-vendor-hook'],text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first,second=builds
    for name,size in [('ahb-code.bin',3066),('reader-code.bin',852),
                      ('ahb-state.bin',852),('ahb-experimental-code.bin',4092)]:
        assert len((first/name).read_bytes())==size
        assert (first/name).read_bytes()==(second/name).read_bytes()
    assert (first/'ahb-state.bin').read_bytes()==b'TTB3'+bytes(848)
    layout=(first/'ahb-layout.txt').read_text()
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    near=(first/'ahb-code.bin').read_bytes()
    def raw(address,size):
        return near[address-0x1001731c:address-0x1001731c+size]
    # Reader first; exactly zero alone branches to legacy. All other returns
    # go to stock epilogue, success=1, every rejection=0 in r5.
    assert branch_target(0x1001732e,*struct.unpack('<HH',raw(0x1001732e,4)))==0x1001736c
    assert raw(0x10017332,12)==bytes.fromhex('002805d001280cbf01250025')
    assert branch_target(0x1001733e,*struct.unpack('<HH',raw(0x1001733e,4)),include_tail=True)==0x1000b9a8
    assert raw(0x10017342,10)==bytes.fromhex('0098019942463b4620b5')
    assert raw(0x1001736c,10)==bytes.fromhex('43f2d53cc2f2000c6047')
    ahb=(first/'ahb-experimental-code.bin').read_bytes()
    lower=ahb[0xfd4:]
    assert lower[:26]==bytes.fromhex('10b56c4682b0ec462cf0070ce546009701950448a168e2684346')
    assert branch_target(0x200033ee,*struct.unpack_from('<HH',lower,26))==0x20003370
    assert lower[30:34]==bytes.fromhex('a54610bd')
    assert lower[36:]==struct.pack('<I',0x100059c4)
    assert 0x20002400+len(ahb)==0x200033fc


def test_lower_hook_argument_and_ownership_model():
    for original_sp in range(0x10004c00,0x10004d00,4):
        for result in (0,1,0xffffffff,2):
            setup0,setup1=0x00346940,0x00180000
            r5,r7,r8=2,0x10005ae0,0x100059ee
            memory={original_sp:setup0,original_sp+4:setup1}
            anchor=original_sp-8
            outgoing=(anchor-8)&~7
            memory[outgoing],memory[outgoing+4]=r7,r5
            args=(0x100059c4,memory[anchor+8],memory[anchor+12],r8,
                  memory[outgoing],memory[outgoing+4])
            assert args==(0x100059c4,setup0,setup1,r8,r7,2)
            # Aligned inner entry adds 16 bytes, not another worst-case 20.
            assert original_sp-(outgoing-16) in (32,36)
            restored_sp=anchor+8
            assert restored_sp==original_sp
            if result==0:
                assert (memory[restored_sp],memory[restored_sp+4],r5)==(setup0,setup1,2)
            else:
                stock_result=1 if result==1 else 0
                assert stock_result==(result==1)
