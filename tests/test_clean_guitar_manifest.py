import copy
import hashlib
import json
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from build_clean_guitar_manifest import build,DISABLE,IMAGE_SHA,MODEL_ENTRY_SHA


def test_exact_clean_candidate_manifest_and_determinism():
    image=(ROOT/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()
    one,two=build(image),build(bytes(image))
    assert json.dumps(one,sort_keys=True,separators=(',',':'))==json.dumps(two,sort_keys=True,separators=(',',':'))
    amp=one['amp_selection']
    assert (amp['catalog_model_index'],amp['service_group_ordinal'],amp['payload_index'],
        amp['payload_bytes'],amp['payload_sha256'],amp['proxy_operation'])==(66,64,67,396,MODEL_ENTRY_SHA,3)
    controls=one['disable_controls']
    assert [c['property'] for c in controls]==list(DISABLE)
    assert [(c['catalog_key'],c['wire_property_id'],c['tag'],c['value_bits']) for c in controls]==[
        (0x240,15,1,0),(0x23f,14,1,0),(0x23e,13,1,0),(0x23d,12,1,0),
        (0x23c,11,1,0),(0x241,16,1,0),(0x242,17,1,0),(0x243,18,1,0),
        (0x245,20,1,0),(0x246,21,1,0)]
    assert one['conditional_controls'][0]['property']=='StudioMode'
    assert not one['authorized_to_send'] and not amp['authorized_to_send']
    assert 'GuitEnable' not in [c['property'] for c in controls]
    priority=one['priority_output_mute_controls']
    assert [(p['property'],p['catalog_key'],p['wire_property_id'],p['tag']) for p in priority]==[
        ('MainOutL',0x399,2,1),('MainOutR',0x39a,5,1),
        ('Ampout',0x39b,6,1),('Headphone',0x261,7,1),
        ('GuitEnable',0x25f,3,2)]
    assert all('0x100879e8' in p['write_route'] for p in priority[:4])
    assert '-45' in priority[4]['write_route']
    abi=one['control_transaction_abi']
    assert abi['maximum_controls_per_transaction']==5
    assert not abi['arbitrary_address'] and abi['persistence']=='volatile only until a separate persistence gate passes'


def test_rejects_wrong_image_and_descriptor_semantics(monkeypatch):
    image=bytearray((ROOT/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    image[-1]^=1
    with pytest.raises(ValueError,match='pinned'):build(bytes(image))
    import build_clean_guitar_manifest as module
    original=module.analyze
    def changed(data):
        result=copy.deepcopy(original(data))
        flow=next(m for m in result['models'] if m['name']=='ToneMatchGuitarFlow')
        next(p for p in flow['properties'] if p['name']=='CabEnable')['raw_words'][3]=3
        return result
    monkeypatch.setattr(module,'analyze',changed)
    with pytest.raises(ValueError,match='CabEnable'):build(bytes(image[:-1])+bytes([image[-1]^1]))
