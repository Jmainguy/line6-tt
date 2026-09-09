"""Combined offline reader placement and actual count-guard execution."""
import os
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_stock_reply_count_normalization import test_raw_count_information_lost as check_normalizer
from test_reader_stock_mask import ROOT
from scan_thumb_calls import branch_target


def test_combined_guard_build_and_execution():
    builds=[]
    for _ in range(2):
        result=subprocess.check_output(['bash',str(ROOT/'tools/build_ahb_state_probe.sh'),'--with-ahb-code'],
            env=dict(os.environ,TT_REPLY_COUNT_GUARD='1'),text=True)
        builds.append(Path(result.split('Offline state probe: ')[1].strip()))
    first,second=builds
    for name in ('reader-code.bin','reply_count_patch.bin','reply_patch.bin',
                 'ahb-experimental-code.bin','ahb-code.bin','ahb-state.bin'):
        assert (first/name).read_bytes()==(second/name).read_bytes()
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(first/'ahb-state.elf')],text=True).splitlines() if len(v:=line.split())==3}
    patch=(first/'reply_count_patch.bin').read_bytes()
    code=(first/'ahb-code.bin').read_bytes()
    assert len(patch)==4
    assert branch_target(0x10082698,*struct.unpack('<HH',patch),include_tail=True)==symbols['tt_reply_count_guard']
    assert 0x1001731c<=symbols['tt_reply_count_guard']<0x1001731c+len(code)<=0x10018000
    assert not subprocess.check_output(['llvm-nm','--undefined-only',str(first/'ahb-state.elf')])
    for request_id in (42,0x80000001,0xffffffff):
        for count,normalized,reads in ((1,4,1),(0x40000001,4,1),(0x40000000,0,0),(0,0,0),(0xfffffff7,0xfffffff7,0)):
            check_normalizer(count,normalized,reads,True,request_id,(patch,code,0x1001731c))
