#!/usr/bin/env python3
"""Save cached Linux TT audio topology; never open PCM or send USB requests."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def descriptors(raw):
    """Lossless length-delimited records, without guessing class semantics."""
    records = []
    offset = 0
    while offset < len(raw):
        if len(raw) - offset < 2:
            raise ValueError('truncated descriptor header')
        size = raw[offset]
        if size < 2 or offset + size > len(raw):
            raise ValueError('invalid descriptor length')
        records.append(dict(offset=offset, type=raw[offset + 1],
                            hex=raw[offset:offset + size].hex()))
        offset += size
    return records


def collect():
    card = Path('/proc/asound/TT').resolve(strict=True)
    if not card.name.startswith('card') or not card.name[4:].isdigit():
        raise ValueError('unexpected ALSA card target')
    interface = (Path('/sys/class/sound') / card.name / 'device').resolve(strict=True)
    device = interface.parent
    def read(name):
        return (device / name).read_text().strip()
    if (read('idVendor'), read('idProduct')) != ('0e41', '5064'):
        raise ValueError('ALSA card is not the expected TT')
    before = (read('busnum'), read('devnum'))
    raw = (device / 'descriptors').read_bytes()
    stream = (card / 'stream0').read_text()
    after = (read('busnum'), read('devnum'))
    if before != after:
        raise ValueError('device changed during observation')
    return dict(format='tt-host-audio-cache-v1',
                observed=datetime.now(timezone.utc).isoformat(),
                usb_sysfs=str(device), alsa_card=str(card),
                bus=before[0], device=before[1], speed=read('speed'),
                descriptors_sha256=hashlib.sha256(raw).hexdigest(),
                descriptors=descriptors(raw), alsa_stream0=stream,
                atomic=False, pcm_opened=False, usb_requests_sent=False,
                audio_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with args.output.open('x') as output:
        json.dump(collect(), output, indent=2)
        output.write('\n')


if __name__ == '__main__':
    main()
