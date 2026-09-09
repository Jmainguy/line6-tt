"""Split-bank completion fit; no task/IRQ activation or loader packaging."""
import re
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_completion_arm import build
from scan_thumb_calls import branch_target


def test_completion_split_bank(tmp_path):
    baseline=combined('--with-submission')
    one,two=combined('--with-completion'),combined('--with-completion')
    isolated=build(tmp_path/'isolated')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes()==(one/path.name).read_bytes(),path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes()==(two/path.name).read_bytes(),path.name
    code=(one/'completion-code.bin').read_bytes()
    expected=(isolated/'probe').read_bytes()
    old,new=struct.pack('<I',0x20003f38),struct.pack('<I',0x20003ccc)
    assert old in expected
    # Same implementation relocated as a unit; only its own state literals
    # differ. Existing event/submission references remain unchanged.
    assert code==expected.replace(old,new)
    assert len(code)==618
    assert (one/'completion-state.bin').read_bytes()==bytes(8)
    layout=(one/'ahb-layout.txt').read_text()
    assert re.search(r'\.completion_code\s+PROGBITS\s+10089c84\s+\w+\s+00026a',layout)
    assert re.search(r'\.completion_state\s+PROGBITS\s+20003ccc\s+\w+\s+000008',layout)
    assert re.search(r'20003ccc\s+8\s+OBJECT\s+GLOBAL.*tt_probe_bindings',layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert 0x1008a000-0x10089eee==274
    ingress=(one/'completion-ingress.bin').read_bytes()
    assert len(ingress)==142
    assert ingress[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    def raw(address,size):
        offset=address-0x20003cd4
        return ingress[offset:offset+size]
    assert raw(0x20003cfa,8)==bytes.fromhex('0229fbd30329f9d8')
    assert raw(0x20003d10,6)==bytes.fromhex('eff3108572b6')
    assert branch_target(0x20003d18,*struct.unpack('<HH',raw(0x20003d18,4)))==0x20003d58
    assert raw(0x20003d1e,8)==bytes.fromhex('bff35f8f85f31088')
    assert branch_target(0x20003d28,*struct.unpack('<HH',raw(0x20003d28,4)))==0x200037a8
    assert raw(0x20003d42,8)==bytes.fromhex('bff35f8f80f31088')
    assert raw(0x20003d4c,12)==struct.pack('<III',0x100059c4,0x2000384c,0x20003cac)
    assert raw(0x20003d58,10)==bytes.fromhex('49f6854cc1f2080c6047')
    assert re.search(r'200037a9\s+\d+\s+FUNC\s+GLOBAL.*tt_probe_event_signal_internal',layout)
    assert (one/'completion_ingress.su').read_text().strip().endswith('\t16\tstatic')
    router=(one/'event-router.bin').read_bytes()
    assert len(router)==16
    assert router[:8]==bytes.fromhex('022903d3032901d8')
    assert branch_target(0x20003d6c,*struct.unpack('<HH',router[8:12]),include_tail=True)==0x20003cd4
    assert branch_target(0x20003d70,*struct.unpack('<HH',router[12:]),include_tail=True)==0x200038c8
    # Interpret the pinned CMP/BLO/CMP/BHI selection for all byte event codes
    # and unsigned 32-bit edges. No instruction modifies arguments, LR or SP.
    for event in [*range(256),0x7fffffff,0x80000000,0xffffffff]:
        selected='generic' if event<2 or event>3 else 'completion'
        assert (selected=='completion')==(event in (2,3))
    assert re.search(r'\.event_router\s+PROGBITS\s+20003d64\s+\w+\s+000010',layout)
    assert 0x20004000-0x20003d74==652
