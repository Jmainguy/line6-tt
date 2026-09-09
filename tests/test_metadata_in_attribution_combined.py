"""Real combined provider binding; no packaging or device access."""
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_metadata_status_capture_route import run_full_capture

def verify_combined(baseline,one,two):
    before={p.name:p.read_bytes() for p in baseline.glob('*.bin')}
    after={p.name:p.read_bytes() for p in one.glob('*.bin')}
    assert after=={p.name:p.read_bytes() for p in two.glob('*.bin')}
    assert set(after)-set(before)=={'lifecycle-in_attribution.bin'}
    assert set(before)<=set(after)
    assert {name for name in before if before[name]!=after[name]}=={'lifecycle-status_route.bin'}
    layout=(one/'ahb-layout.txt').read_text()
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert re.search(r'1402fedd\s+224\s+FUNC\s+GLOBAL.*tt_status_attribution_provider',layout)
    assert not re.search(r'10001061.*tt_status_attribution_provider',layout)
    # The separate cancellation terminal is still a harness binding.
    assert re.search(r'10001021.*tt_metadata_cancel_terminal',layout)
    assert len(after['lifecycle-in_attribution.bin'])==224
    spans=[]
    for name,address,size in re.findall(r'\]\s+(\S+)\s+PROGBITS\s+([0-9a-f]+)\s+\w+\s+([0-9a-f]+)',layout):
        a,n=int(address,16),int(size,16)
        if n:spans.append((a,a+n,name))
    for left,right in zip(sorted(spans),sorted(spans)[1:]):assert left[1]<=right[0],(left,right)
    assert 0x14030000-(0x1402fedc+224)==68
    chunks={a:after['lifecycle-'+name+'.bin'] for a,name in (
        (0x10012100,'status_patch'),(0x10017ff0,'status_veneer'),
        (0x1402f000,'status_capture'),(0x1402f100,'status_route'))}
    chunks[0x1402db50]=after['shared-submission.bin']
    for token in (0,0x8000,0x18008,0xffffffff):
        for bits in (0x10000,0x10001):
            run_full_capture(chunks,token,bits,
                (after['lifecycle-in_attribution.bin'],0x20003cac,0x1402fedc))

def test_combined_attribution():
    verify_combined(combined('--with-spifi-metadata-lifecycle-shared-core'),
                    combined('--with-spifi-in-attribution'),
                    combined('--with-spifi-in-attribution'))
