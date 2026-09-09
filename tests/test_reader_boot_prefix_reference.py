"""An apparent boot-prefix literal actually indexes the known MainCode bank.

This closes one read-path lead, not all possible computed prefix references.
"""
import re
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import ROOT,stock_bytes


def test_boot_prefix_reference_exports_match_stock():
    raw=stock_bytes()
    count=0
    for name in ('boot-prefix-literal-raw','boot-prefix-literal-user-raw'):
        for line in (ROOT/f'evidence/derived/firmware/phase6/{name}.txt').read_text().splitlines():
            m=re.match(r'^([0-9a-f]{8}):((?: [0-9a-f]{2})+) ',line)
            assert m,line
            data=bytes.fromhex(m[2])
            assert raw(int(m[1],16),len(data))==data
            count+=1
    assert count>60


def test_guarded_table_read_never_reaches_boot_prefix():
    raw=stock_bytes()
    base=struct.unpack('<I',raw(0x10086164,4))[0]
    assert base==0x1400ffa8
    # R3 = (R1-0x238)-5; unsigned R3>5 skips the byte read.
    assert raw(0x1008609a,10)==bytes.fromhex('a1f50e73053b052b2bd8')
    # R2=literal+R1; LDRB R2,[R2,#-5]. Literal alone is not read address.
    assert raw(0x100860a4,8)==bytes.fromhex('2f4a8a1812f8052c')
    assert 0x100860a4+4+0x2f*4==0x10086164
    # Unsigned modular subtraction is bijective. The six accepted R3 values
    # correspond exactly to R1=0x23d..0x242, including no wrapped alternative.
    accepted=[(index+0x23d)&0xffffffff for index in range(6)]
    addresses=[(base+r1-5)&0xffffffff for r1 in accepted]
    assert addresses==list(range(0x140101e0,0x140101e6))
    assert all(0x14010000<=address<0x1402d004 for address in addresses)
    for rejected in (0,1,0x23c,0x243,0xffffffff,0x8000023d):
        assert ((rejected-0x23d)&0xffffffff)>5
