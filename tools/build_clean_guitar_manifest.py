"""Build a pinned clean-guitar experiment manifest; never sends or writes it."""
import hashlib
import json
from pathlib import Path

from catalog_audio_properties import analyze
from firmware_catalog_symbols import IMAGE_SHA

MODEL_ENTRY_SHA='c79555eaee38207efec153f93e39afa6d2e54b8dd518eee58e7073e9871202a6'
DISABLE=('FX1Enable','FX2Enable','FX3Enable','FX4Enable','WahEnable',
         'VolumePedalEnable','PostCompEnable','PostEQEnable','GateEnable','CabEnable')


def build(image):
    if hashlib.sha256(image).hexdigest()!=IMAGE_SHA:
        raise ValueError('expected pinned image 5')
    decoded=analyze(image)
    flow=next(m for m in decoded['models'] if m['name']=='ToneMatchGuitarFlow')
    by_name={p['name']:p for p in flow['properties']}
    controls=[]
    for name in DISABLE:
        prop=by_name[name];words=prop['raw_words']
        if words[3]!=1 or words[5:7]!=[0,0]:
            raise ValueError(f'{name} is not a pinned tag-1 zero-disable control')
        controls.append(dict(service='GuitarProc',property=name,catalog_key=words[2],
            wire_property_id=words[4],tag=1,value_bits=0,
            semantics='catalog-bounded disable candidate, not live clean-path proof'))
    # StudioMode selects cab/output behavior and is deliberately conditional:
    # CabEnable=0 does not prove this control has no residual effect.
    studio=by_name['StudioMode']['raw_words']
    root=next(m for m in decoded['models'] if m['name']=='ToneMatchDesktopMain')
    root_by_name={p['name']:p for p in root['properties']}
    priority=[]
    for name,role in (('MainOutL','main_left'),('MainOutR','main_right'),
                      ('Ampout','amp_out'),('Headphone','headphone')):
        words=root_by_name[name]['raw_words']
        priority.append(dict(service='Root',property=name,role=role,
            catalog_key=words[2],wire_property_id=words[4],tag=words[3],
            value_bits=[0,1],write_route='root normalized setter 0x100879e8',
            normalization='float clamped to 0..1; tag-1 sends integer(value > 0.5)',
            rollback='read original through acknowledged fixed getter; restore exact bit'))
    guit=root_by_name['GuitEnable']['raw_words']
    priority.append(dict(service='Root',property='GuitEnable',role='guitar_mute',
        catalog_key=guit[2],wire_property_id=guit[4],tag=guit[3],value_bits=[0,1],
        write_route='not root normalized setter: tag-2 is rejected with -45',
        normalization='zero=mute and one=enabled; use proved tuner/service-specific route only',
        rollback='journal acknowledged original and restore through the same proved route'))
    return dict(schema='line6-tt-clean-guitar-experiment-v1',image5_sha256=IMAGE_SHA,
        amp_selection=dict(service='Amp',catalog_symbol='Bypass',display_name='No Amp',
            catalog_model_index=66,service_group_ordinal=64,payload_index=67,
            payload_bytes=396,payload_sha256=MODEL_ENTRY_SHA,
            proxy_operation=3,authorized_to_send=False),
        disable_controls=controls,
        conditional_controls=[dict(service='GuitarProc',property='StudioMode',
            catalog_key=studio[2],wire_property_id=studio[4],tag=studio[3],
            allowed_value_bits=[0,1],resolution='differential measurement required')],
        priority_output_mute_controls=priority,
        control_transaction_abi=dict(version=1,operation_order=[
            'fixed acknowledged read','journal original bits','single bounded write',
            'fixed acknowledged readback','reverse-order compensating rollback on mismatch'],
            maximum_controls_per_transaction=5,arbitrary_address=False,
            partial_success='failure; rollback every previously verified write',
            persistence='volatile only until a separate persistence gate passes'),
        preserve_and_measure=['GuitInputGain','GuitOutputGain','ChannelVolume','Master',
            'MainOutL','MainOutR','Ampout','Headphone'],
        exclusions=['GuitEnable must remain enabled; zero is guitar mute, not bypass',
            'Mix and Post placement values are not processing enables',
            'Catalog defaults are not current DSP values or acknowledgements'],
        requirements=['bounded readback before each write','journal every original value',
            'compensating rollback in reverse order','select No Amp before disabling stages',
            'measure USB capture and every claimed output'],authorized_to_send=False)


if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    result=build((root/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    print(json.dumps(result,indent=2))
