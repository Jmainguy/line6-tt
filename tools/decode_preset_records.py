"""Decode an extracted stock preset record stream offline; never send it.

Framing source: image-0 function 0x1008366c. This is not an SD filesystem
parser or DSP wire decoder. Stored symbol words remain raw: stock remaps
them through 0x100840f8. Reject unknown tags instead of imitating the stock
reader's permissive default. No pointer following or string interpretation.
"""
import argparse
import json
import struct
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024
MAX_RECORDS = 100_000


def decode(data):
    if len(data) > MAX_BYTES:
        raise ValueError('record stream exceeds offline size limit')
    offset = 0
    records = []
    while offset < len(data):
        if len(records) >= MAX_RECORDS:
            raise ValueError('too many records')
        start = offset
        if len(data) - offset < 6:
            raise ValueError(f'truncated header at {start}')
        key, tag = struct.unpack_from('<IH', data, offset)
        offset += 6
        if tag == 0:
            size = 0
        elif tag in (1, 2, 3, 7):
            size = 4
        elif tag in (4, 6):
            if len(data) - offset < 4:
                raise ValueError(f'truncated length at {start}')
            size = struct.unpack_from('<I', data, offset)[0]
            offset += 4
        else:
            raise ValueError(f'unsupported tag {tag} at {start}')
        if size > len(data) - offset:
            raise ValueError(f'truncated payload at {start}')
        payload = data[offset:offset + size]
        offset += size
        record = dict(offset=start, end=offset, stored_key=key, tag=tag,
                      payload_hex=payload.hex())
        if tag in (1, 2, 3, 7):
            record['raw_u32'] = struct.unpack('<I', payload)[0]
        records.append(record)
    return dict(bytes=len(data), records=records, symbol_remapping_applied=False,
                nesting_validated=False, replay_authorized=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stream', type=Path)
    args = parser.parse_args()
    with args.stream.open('rb') as source:
        data = source.read(MAX_BYTES + 1)
    print(json.dumps(decode(data), indent=2))
