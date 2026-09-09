"""Decode the pinned stock image-9 bank using its sector/length directory.

Offline only. Logical selection mapping comes from 0x10016010; directory
lookup uses 0x10085520 -> 0x10085264 -> 0x10085076. Factory bytes are
not a claim about the current working-bank selection or DSP state.
"""
import hashlib
import json
import struct
from pathlib import Path

from decode_preset_records import decode

BANK_SHA = '51b91ef71bec9410492d2aeba9fd4bb3af858938987476c5369cbce0de6b6c79'


def analyze(bank):
    if hashlib.sha256(bank).hexdigest() != BANK_SHA:
        raise ValueError('expected pinned stock image 9')
    presets = []
    for selection in range(100):
        internal = selection + 9
        entry = 4 + (internal + 1) * 8
        sector, size = struct.unpack_from('<II', bank, entry)
        start = sector * 512
        end = start + size
        if not size or start < 2048 or end > len(bank):
            raise ValueError(f'invalid directory entry for selection {selection}')
        stream = bank[start:end]
        parsed = decode(stream)
        presets.append(dict(selection=selection, internal_id=internal,
                            directory_offset=entry, stream_offset=start,
                            stream_bytes=size,
                            stream_sha256=hashlib.sha256(stream).hexdigest(),
                            decoded=parsed))
    return dict(bank_sha256=BANK_SHA, source='stock factory bank',
                current_device_state=False, presets=presets)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    report = analyze(args.bank.read_bytes())
    with args.report.open('x') as destination:
        json.dump(report, destination, indent=2)
        destination.write('\n')
    print(f"Decoded {len(report['presets'])} factory presets")
