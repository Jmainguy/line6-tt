"""Decode one bounded copied iWRAP frame; never access a device or follow pointers."""
import argparse
import hashlib
import json
from pathlib import Path

from analyze_bluetooth_commands import analyze


def decode(frame, stock_image):
    vocabulary = analyze(stock_image)  # Requires exact stock source hash.
    if not 5 <= len(frame) <= 1028:
        raise ValueError('expected one complete frame of 5..1028 bytes')
    if frame[0] != 0xbf:
        raise ValueError('invalid frame marker')
    if frame[2] & 0xfc:
        raise ValueError('reserved length flags are nonzero')
    length = (frame[2] << 8) | frame[3]
    if len(frame) != length + 5:
        raise ValueError('declared length differs from copied frame length')
    channel = frame[1]
    if frame[-1] != channel ^ 0xff:
        raise ValueError('invalid complemented channel trailer')
    payload = frame[4:-1]
    event = None
    if channel == 0xff:
        for candidate in vocabulary['event_prefixes']:
            if payload.startswith(candidate['prefix'].encode('ascii')):
                event = candidate
                break
    return dict(source_sha256=vocabulary['source_sha256'],
                frame_sha256=hashlib.sha256(frame).hexdigest(),
                channel=channel, payload_length=length,
                frame_kind='control' if channel == 0xff else 'data',
                event_index=(event['index'] if event else 16) if channel == 0xff else 17,
                event_prefix=event['prefix'] if event else None,
                scope='Copied frame only; not atomic/live state or module capability proof.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frame', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    # Bound input acquisition as well as parsing, and reject trailing data.
    with args.frame.open('rb') as source:
        frame = source.read(1029)
    print(json.dumps(decode(frame, (root / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()), indent=2))
