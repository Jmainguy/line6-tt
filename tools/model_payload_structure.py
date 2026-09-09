"""Pinned numeric-payload structural inventory; region meanings unassigned."""
import hashlib
import json
from pathlib import Path
import struct
from analyze_firmware_corpus import numeric_bundle

IMAGE_SHA = 'af1d19338c4e25ba2df7d3336b70eb354c889865329c10dba1816f20401008ef'


def partition(payload):
    if len(payload) % 4 or len(payload) < 52:
        raise ValueError('payload is not a complete word/header sequence')
    words = struct.unpack('<' + 'I' * (len(payload) // 4), payload)
    if words[:2] != (3, 2):
        raise ValueError('unsupported payload header')
    specs = [(2, 4), (6, 1), (10, 4), (4, 2), (8, 2)]
    regions = []
    cursor = words[2]
    if cursor < 13 or cursor > len(words):
        raise ValueError('invalid first region offset')
    for header_index, stride in specs:
        start, count = words[header_index:header_index + 2]
        end = start + count * stride
        if start != cursor or end > len(words):
            raise ValueError('regions not contiguous/in bounds')
        regions.append(dict(header_word=header_index, offset_words=start,
                            count=count, inferred_stride_words=stride,
                            raw_words=list(words[start:end])))
        cursor = end
    if cursor != len(words):
        raise ValueError('unaccounted trailing words')
    return dict(header_words=list(words[:13]), prefix_words=list(words[13:words[2]]),
                regions=regions, semantic_labels_assigned=False)


def analyze(image):
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError('expected pinned image 6')
    checked, unsupported, bypass = [], [], None
    for entry in numeric_bundle(image)['entries']:
        start = entry['file_offset']
        payload = image[start:start + entry['byte_length']]
        if payload[:8] != struct.pack('<II', 3, 2):
            unsupported.append(entry['index'])
            continue
        parsed = partition(payload)
        checked.append(entry['index'])
        if entry['index'] == 67:
            bypass = dict(entry=entry, partition=parsed)
    return dict(image6_sha256=IMAGE_SHA, checked_entries=checked,
                unsupported_header_entries=unsupported, bypass=bypass,
                scope='Cross-corpus structural inference, not DSP execution or clean-signal proof.')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    result = analyze((root / 'evidence/derived/l6ia/image-06-decoded.bin').read_bytes())
    (root / 'evidence/derived/firmware/phase6/bypass-payload-structure.json').write_text(
        json.dumps(result, indent=2) + '\n')
