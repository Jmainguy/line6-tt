import sys
from pathlib import Path
import struct
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from decode_live_service_table import decode,from_transcript


def inputs():
    directory=ROOT/'evidence/derived/firmware/phase6/ahw1-dtx1-state-20260831/boot-check-02'
    text=(directory/'service-table-transcript.json').read_text()
    return text,(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes(),(ROOT/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()


def test_live_table_bounded_decode():
    text,stock,catalog=inputs()
    result=decode(from_transcript(text),stock,catalog)
    assert len(result['records'])==16
    assert all(r['object_pointer_observed_nonzero'] for r in result['records'])
    assert all(r['peer_handle'] is None and not r['live_binding_authorized'] for r in result['records'])
    assert not result['pointers_followed'] and not result['submission_authorized']


def test_reject_partial_reordered_crc_corrupt():
    text,_,_=inputs()
    lines=text.splitlines()
    for invalid in ('\n'.join(lines[:-1]),'\n'.join(reversed(lines)),text.replace('54544d31','54544d30',1)):
        with pytest.raises(ValueError):
            from_transcript(invalid)


def test_capacity_and_metadata_are_not_host_policy():
    text,stock,catalog=inputs()
    for offset,value in ((0,123),(8,0x10000000),(16,0xffffffff)):
        data=bytearray(from_transcript(text))
        struct.pack_into('<I',data,offset,value)
        with pytest.raises(ValueError):
            decode(data,stock,catalog)
