"""Decode a supplied fixed DSP TX metadata copy; no device access or writes."""
import struct
import hashlib
import re

STORAGE = 0x10008A0C
CAPACITY = 512
MASK = 0xFFFFFFFF


def decode_transcript(text):
    match = re.fullmatch(
        r'atomic=false submission_authorized=false raw=\[([0-9a-f]{8}(?:, [0-9a-f]{8}){7})\]\n?',
        text,
    )
    if match is None:
        raise ValueError('expected one exact native DSP TX snapshot line')
    data = struct.pack('<8I', *(int(word, 16) for word in match[1].split(', ')))
    return dict(metadata_sha256=hashlib.sha256(data).hexdigest(), **decode(data))


def decode(data):
    if len(data) != 32:
        raise ValueError('DSP TX metadata must contain exactly 32 bytes')
    raw = struct.unpack('<8I', data)
    storage, capacity, read_cursor, write_cursor, dispatched, released, accounted, published = raw
    queued = (published - dispatched) & MASK
    in_flight = (dispatched - released) & MASK
    # +0x18 is incremented AFTER copying, not an advance reservation.
    # These distances cannot detect a producer paused before its updates.
    unpublished = (accounted - published) & MASK
    occupied = (accounted - released) & MASK
    plausible = (
        storage == STORAGE and capacity == CAPACITY
        and read_cursor < CAPACITY and write_cursor < CAPACITY
        and occupied <= CAPACITY
        and unpublished + queued + in_flight == occupied
        and read_cursor == dispatched % CAPACITY
        and write_cursor == accounted % CAPACITY
    )
    return dict(raw_words=list(raw), queued_bytes_raw=queued,
                in_flight_bytes_raw=in_flight, unpublished_bytes_raw=unpublished,
                occupied_bytes_raw=occupied,
                plausible_free_bytes=CAPACITY - occupied if plausible else None,
                structurally_plausible=plausible, atomic=False,
                submission_authorized=False,
                caveat='A non-atomic metadata copy cannot reserve space or prove producer ownership.')


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Offline-only native DSP TX snapshot decoder')
    parser.add_argument('transcript', type=Path)
    args = parser.parse_args()
    print(json.dumps(decode_transcript(args.transcript.read_text()), indent=2))
