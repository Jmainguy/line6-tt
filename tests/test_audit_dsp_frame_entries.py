import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from audit_dsp_frame_entries import audit


def test_pinned_inner_calls_stay_inside_wrapped_frame_bodies():
    result=audit((ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    grouped={target:[x['address'] for x in result['direct_candidates'] if x['target']==target]
             for target in (0x10082488,0x1008249a,0x100824cc,0x100824fa,0x1008257a)}
    assert grouped[0x10082488]==[0x100824b6,0x100824c6,0x1008254e,0x100825b8]
    assert grouped[0x1008249a]==[0x100824ee,0x10082524,0x100825a4]
    assert [len(grouped[t]) for t in (0x100824cc,0x100824fa,0x1008257a)]==[16,3,5]
    assert not result['literal_candidates']
    assert not result['complete_producer_coverage']
    assert result['scope']['secondary'] and result['scope']['unconditional_bw']


def test_unpinned_image_rejected():
    with pytest.raises(ValueError):
        audit(b'untrusted image')
