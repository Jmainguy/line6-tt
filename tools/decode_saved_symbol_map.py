"""Read the fixed symbol-map object from an original saved SD image, offline."""
import hashlib
import json
import struct
from pathlib import Path

from firmware_catalog_symbols import extract

STORE_OFFSET = 0x09000200
SECTOR_SIZE = 512
STORE_CAPACITY_SECTORS = 0x2000
OBJECT_OFFSET = 0x09000600
OBJECT_SIZE = 0x1ffc00
VALID_DISPLACEMENTS = (2, 0x1000)


def resolve_object_offset(directory_entry: bytes) -> int:
    if len(directory_entry) != 8:
        raise ValueError('unexpected object-0 directory entry length')
    displacement, length = struct.unpack('<II', directory_entry)
    if length != OBJECT_SIZE or displacement not in VALID_DISPLACEMENTS:
        raise ValueError(
            f'unexpected object-0 directory entry: displacement=0x{displacement:x} length=0x{length:x}'
        )
    if displacement * SECTOR_SIZE + length > STORE_CAPACITY_SECTORS * SECTOR_SIZE:
        raise ValueError('object-0 directory entry exceeds store capacity')
    return STORE_OFFSET + displacement * SECTOR_SIZE


def analyze(data, image5, *, object_offset: int = OBJECT_OFFSET):
    raw_catalog, catalog = extract(image5)
    if len(data) != OBJECT_SIZE:
        raise ValueError('unexpected symbol object size')
    magic, version, names, forward, reverse, stored_count, runtime_count = struct.unpack_from('<7I', data)
    if (magic, version, names, forward, reverse, stored_count, runtime_count) != (
            0x50414348, 0x02610000, 0x80200, 0x40200, 0x200, 953, 944):
        raise ValueError('unexpected saved-map layout or version')
    if data[names:names + len(raw_catalog)] != raw_catalog:
        raise ValueError('embedded catalog differs from pinned firmware')
    mapping = struct.unpack_from(f'<{stored_count}I', data, forward)
    inverse = struct.unpack_from(f'<{runtime_count}I', data, reverse)
    entries = []
    for stored, runtime in enumerate(mapping):
        if runtime == 0xffffffff:
            entries.append(dict(stored_id=stored, runtime_id=None, name=None))
            continue
        if runtime >= runtime_count:
            raise ValueError('out-of-range runtime symbol')
        entries.append(dict(stored_id=stored, runtime_id=runtime,
                            name=catalog.by_id(runtime).name))
    for runtime, stored in enumerate(inverse):
        if stored >= stored_count or mapping[stored] != runtime:
            raise ValueError('reverse mapping does not round-trip')
    return dict(object_sha256=hashlib.sha256(data).hexdigest(),
                object_offset=object_offset, object_bytes=len(data),
                version=version, stored_count=stored_count,
                runtime_count=runtime_count, entries=entries,
                firmware_catalog_sha256=hashlib.sha256(raw_catalog).hexdigest(),
                current_device_state=False)


def read_saved_map(path, image5):
    # Fixed bounded file reads only. No device access, mounting or writes.
    if not path.is_file():
        raise ValueError('expected saved regular file')
    with path.open('rb') as source:
        source.seek(STORE_OFFSET + 12)
        directory = source.read(8)
        object_offset = resolve_object_offset(directory)
        source.seek(object_offset)
        data = source.read(OBJECT_SIZE)
    return analyze(data, image5, object_offset=object_offset)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved_card', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = read_saved_map(args.saved_card,
                           (root / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    with args.report.open('x') as destination:
        json.dump(report, destination, indent=2)
        destination.write('\n')
    print(f"Verified {report['stored_count']} stored slots and {report['runtime_count']} inverse mappings")
