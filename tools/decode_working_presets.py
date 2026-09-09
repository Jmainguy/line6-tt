"""Decode historical working presets and symbols from the same saved card.

No live I/O or writes to the acquisition. This annotates record roles and
symbols, not current DSP state, routing topology, or bypass correctness.
"""
import hashlib
import json
import struct
import zlib
from pathlib import Path

from decode_preset_records import decode
from decode_saved_symbol_map import read_saved_map

STORE_OFFSET = 0x09400200
STORE_SIZE = 0x80000


def verify_crc_table(image):
    from amplifi_loader_elements import parse_primary_elements
    from analyze_ssp1_framing import STOCK_SHA
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    element = next(e for e in parse_primary_elements(image)
                   if e.destination <= 0x20001aec and e.runtime_end >= 0x20001eec)
    offset = element.file_offset_for_runtime(0x20001aec)
    expected = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ (0xedb88320 if value & 1 else 0)
        expected.append(value)
    if struct.unpack_from('<256I', image, offset) != tuple(expected):
        raise ValueError('stock CRC lookup table differs')


def verify_directories(store):
    if len(store) != STORE_SIZE:
        raise ValueError('unexpected working-store size')
    copies = []
    for offset in (0, 1024):
        stored = struct.unpack_from('<I', store, offset)[0]
        calculated = zlib.crc32(store[offset + 4:offset + 4 + 127 * 8])
        if stored != calculated:
            raise ValueError(f'directory CRC mismatch at {offset}')
        copies.append(dict(offset=offset, crc32=stored))
    if store[4:1020] != store[1028:2044]:
        raise ValueError('valid directory copies disagree; reconciliation required')
    return copies


def annotate(records, mapping):
    remaining = 0
    result = []

    def symbol(stored):
        if stored >= len(mapping):
            raise ValueError(f'stored symbol out of range: {stored}')
        return dict(mapping[stored])

    for record in records:
        item = dict(record)
        if remaining:
            if record['stored_key'] >= 0x80000000:
                raise ValueError('control record within property block')
            item['property_symbol'] = symbol(record['stored_key'])
            remaining -= 1
        elif record['stored_key'] == 0x80000006:
            if record['tag'] != 2:
                raise ValueError('property count must have tag 2')
            remaining = record['raw_u32']
            if remaining > len(records):
                raise ValueError('property count exceeds stream')
        if record['tag'] == 7:
            item['value_symbol'] = symbol(record['raw_u32'])
        result.append(item)
    if remaining:
        raise ValueError('unfinished property block')
    return result


def hierarchy(records):
    """Strict structural subset of 0x10083d84/0x10083a8c; not audio routing."""
    section_type = None
    section_open = False
    stack = []
    objects = []
    pending = 0
    for record in records:
        key, tag = record['stored_key'], record['tag']
        if pending:
            if not stack or 'property_symbol' not in record:
                raise ValueError('property outside object or unannotated')
            objects[stack[-1]]['properties'].append(record)
            pending -= 1
            continue
        if key == 0x80000000:
            if section_open or stack or section_type is not None or tag != 2:
                raise ValueError('invalid section type')
            section_type = record['raw_u32']
        elif key == 0x80000001:
            if section_open or section_type not in (1, 2) or tag != 2:
                raise ValueError('invalid section start')
            section_open = True
        elif key == 0x80000002:
            if not section_open or stack or tag != 0:
                raise ValueError('invalid section end')
            section_open, section_type = False, None
        elif key == 0x80000003:
            if not section_open or section_type != 1 or tag != 7 or len(stack) >= 16:
                raise ValueError('invalid object start or excessive depth')
            symbol = record.get('value_symbol')
            if not symbol or symbol['runtime_id'] is None:
                raise ValueError('unresolved object symbol')
            parent = stack[-1] if stack else None
            path = ([] if parent is None else objects[parent]['path']) + [symbol['name']]
            objects.append(dict(parent=parent, path=path, symbol=symbol,
                                models=[], properties=[]))
            stack.append(len(objects) - 1)
        elif key == 0x80000004:
            if not stack or tag != 0:
                raise ValueError('unmatched object end')
            stack.pop()
        elif key == 0x80000005:
            if not stack or tag != 7 or 'value_symbol' not in record:
                raise ValueError('model outside object')
            objects[stack[-1]]['models'].append(record['value_symbol'])
        elif key == 0x80000006:
            if not stack or tag != 2:
                raise ValueError('property block outside object')
            pending = record['raw_u32']
            if pending > len(records):
                raise ValueError('property count exceeds records')
        elif key < 0x80000000 and section_open and section_type == 2 and not stack:
            pass  # Preserve metadata in the flat report; it is not a DSP property.
        else:
            raise ValueError('unexpected record in hierarchy')
    if stack or section_open or section_type is not None or pending:
        raise ValueError('unfinished hierarchy')
    return objects


def analyze(store, mapping):
    if len(store) != STORE_SIZE:
        raise ValueError('unexpected working-store size')
    directories = verify_directories(store)
    presets = []
    ranges = []
    for selection in range(100):
        internal = selection + 9
        entry = 4 + (internal + 1) * 8
        sector, size = struct.unpack_from('<II', store, entry)
        start, end = sector * 512, sector * 512 + size
        if size == 0:
            presets.append(dict(selection=selection, internal_id=internal,
                                empty=True, directory_offset=entry))
            continue
        if size > 4096 or start < 2048 or end > len(store):
            raise ValueError(f'invalid working-preset bounds: {selection}')
        if any(start < other_end and other_start < end for other_start, other_end in ranges):
            raise ValueError('overlapping working presets')
        ranges.append((start, end))
        stream = store[start:end]
        parsed = decode(stream)
        records = annotate(parsed['records'], mapping['entries'])
        objects = hierarchy(records)
        presets.append(dict(selection=selection, internal_id=internal,
                            directory_offset=entry, card_offset=STORE_OFFSET + start,
                            stream_bytes=size, stream_sha256=hashlib.sha256(stream).hexdigest(),
                            records=records, objects=objects))
    return dict(source='original saved-card working store', current_device_state=False,
                store_offset=STORE_OFFSET, store_bytes=len(store),
                store_sha256=hashlib.sha256(store).hexdigest(),
                symbol_object_sha256=mapping['object_sha256'],
                directory_crc_verified=True, directories=directories,
                directory_entries_identical=True, nesting_validated=True,
                presets=presets)


def read_saved(path, image5):
    root = Path(__file__).resolve().parents[1]
    verify_crc_table((root / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
    mapping = read_saved_map(path, image5)
    with path.open('rb') as source:
        source.seek(STORE_OFFSET)
        store = source.read(STORE_SIZE)
    return analyze(store, mapping)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved_card', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = read_saved(args.saved_card,
                        (root / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    with args.report.open('x') as destination:
        json.dump(report, destination, indent=2)
        destination.write('\n')
    print(f"Decoded {sum(not p.get('empty', False) for p in report['presets'])} nonempty working presets")
