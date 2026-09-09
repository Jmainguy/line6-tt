"""Bind historical preset properties to exact pinned catalog state records.

0x10081a3c uses model +0x18 count, +0x28 offset, 20-byte stride.
0x10082e14 matches state-record +8 and returns +16. These are NOT the
32-byte live-property records, and the result does not authorize DSP writes.
"""
import json
import struct
from pathlib import Path

from firmware_catalog_symbols import extract, IMAGE_SHA
from decode_working_presets import read_saved


def bind(report, image):
    _, symbols = extract(image)
    base, count = struct.unpack_from('<II', image, 24)
    models = {}
    for index in range(count):
        words = struct.unpack_from('<14I', image, base + index * 56)
        states = {}
        size, offset = words[6], words[10]
        if offset + size * 20 > len(image):
            raise ValueError('state table exceeds catalog')
        for ordinal in range(size):
            location = offset + ordinal * 20
            state = struct.unpack_from('<5I', image, location)
            if state[2] in states:
                raise ValueError('duplicate state symbol in model')
            states[state[2]] = dict(ordinal=ordinal, file_offset=location,
                                   name=symbols.by_id(state[2]).name,
                                   raw_words=list(state), descriptor_id=state[4])
        if words[2] in models:
            raise ValueError('duplicate model symbol')
        models[words[2]] = dict(index=index, name=symbols.by_id(words[2]).name,
                                states=states)
    presets = []
    for preset in report['presets']:
        objects = []
        for obj in preset['objects']:
            if len(obj['models']) != 1:
                raise ValueError('expected one selected model per saved object')
            model = models[obj['models'][0]['runtime_id']]
            properties = []
            for prop in obj['properties']:
                state = model['states'].get(prop['property_symbol']['runtime_id'])
                if state is None:
                    raise ValueError('saved property missing from selected model states')
                properties.append(dict(record_offset=prop['offset'], state=state,
                                       value_tag=prop['tag'], payload_hex=prop['payload_hex']))
            objects.append(dict(path=obj['path'], model=model['name'],
                                catalog_model_index=model['index'], properties=properties))
        presets.append(dict(selection=preset['selection'], objects=objects))
    return dict(image5_sha256=IMAGE_SHA, store_sha256=report['store_sha256'],
                symbol_object_sha256=report['symbol_object_sha256'],
                current_device_state=False, write_authorized=False, presets=presets)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved_card', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    image = (Path(__file__).resolve().parents[1] / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()
    result = bind(read_saved(args.saved_card, image), image)
    with args.report.open('x') as destination:
        json.dump(result, destination, indent=2)
        destination.write('\n')
    print('Bound', sum(len(o['properties']) for p in result['presets'] for o in p['objects']), 'state records')
