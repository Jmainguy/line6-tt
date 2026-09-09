import sys
import struct
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'tests')]
from decode_service_snapshot import decode
from test_decode_live_service_table import inputs
from decode_live_service_table import from_transcript


def fixture():
    text,stock,catalog=inputs()
    table=from_transcript(text)
    snapshot=bytearray(2404)
    for i in range(16):
        struct.pack_into('<8I',snapshot,i*32,0,0xdead0000+i,0,0,66,0,0,0)
    # Root descriptor byte +4 is the tag, not the full padded word.
    struct.pack_into('<5I',snapshot,512,0x240,0xaabbcc01,3,10,20)
    return table,snapshot,stock,catalog


def test_saved_bytes_only_and_separate_identities():
    table,snapshot,stock,catalog=fixture()
    result=decode(table,table,snapshot,stock,catalog)
    root=result['records'][0]
    assert root['observed_peer_handle_word']==0xdead0000
    assert root['observed_model_identity_word']==66
    prop=root['properties'][0]
    assert (prop['catalog_key'],prop['wire_property_id'],prop['tag'])==(0x240,3,1)
    assert prop['tag_padding_hex']=='ccbbaa'
    assert prop['scalar_tag_candidate'] and not prop['live_binding_authorized']
    assert not result['atomic'] and not result['object_lifetimes_verified']
    assert not result['submission_authorized']
    assert len(result['records'][12]['properties'])==0


def test_reject_changed_table_or_wrong_length():
    table,snapshot,stock,catalog=fixture()
    changed=bytearray(table)
    changed[4]^=1
    with pytest.raises(ValueError,match='table changed'):
        decode(table,changed,snapshot,stock,catalog)
    for data in (snapshot[:-1],snapshot+b'\0'):
        with pytest.raises(ValueError,match='2404'):
            decode(table,table,data,stock,catalog)


def test_outside_or_unaligned_object_pointer_never_followed():
    table,snapshot,stock,catalog=fixture()
    for pointer in (0,0xdeadbeef,0x10004369,0x10004568):
        changed=bytearray(table)
        struct.pack_into('<I',changed,4,pointer)
        result=decode(changed,changed,snapshot,stock,catalog)
        root=result['records'][0]
        assert not root['object_snapshot_available']
        assert 'observed_peer_handle_word' not in root
