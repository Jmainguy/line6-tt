#!/usr/bin/env python3
"""Bounded, read-only post-boot observation. Not an audio acceptance test."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

IDENTITY = 'build_id=jmainguy-2026083001'
IDLE = re.compile(r'bridge_state=0 error=0 total_length=0 next_packet=0 payload_crc=0x00000000')


def collect(client, record, run=subprocess.run):
    def command(name):
        result = run([str(client), name], capture_output=True, text=True, timeout=45)
        record['commands'].append(dict(command=name, exit_code=result.returncode,
                                       stdout=result.stdout, stderr=result.stderr))
        if result.returncode:
            raise ValueError(f'{name} failed; no further commands sent')
        return result.stdout.strip()

    if not IDLE.fullmatch(command('bridge-status')):
        raise ValueError('fresh idle bridge not observed; normal reboot may still be pending')
    if command('build-id') != IDENTITY:
        raise ValueError('unexpected build identity; refusing new snapshot command')
    # Rust validates exact wire framing; these labels preserve interpretation.
    snapshot = command('effect-shadows')
    if 'source=local_shadow atomic=false dsp_acknowledged=unknown bypass=unproven' not in snapshot:
        raise ValueError('missing raw-state interpretation label')
    for name in ('version', 'companion-signature', 'audio-clock-snapshot',
                 'i2s0-snapshot', 'usb0-snapshot', 'gpdma-snapshot'):
        command(name)
    if not IDLE.fullmatch(command('bridge-status')):
        raise ValueError('bridge no longer idle/error-free after observations')
    record['observation_passed'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    client = Path(__file__).resolve().parents[1] / 'target/release/line6-tt'
    record = dict(format='line6-effect-snapshot-boot-v1',
                  started=datetime.now(timezone.utc).isoformat(),
                  client_sha256=hashlib.sha256(client.read_bytes()).hexdigest(),
                  observation_passed=False, audio_acceptance=False, commands=[])
    # Refuse overwrites before accessing USB; preserve partial evidence on failure.
    with args.output.open('x') as stream:
        try:
            collect(client, record)
        except Exception as error:
            record['error'] = str(error)
            raise
        finally:
            record['finished'] = datetime.now(timezone.utc).isoformat()
            json.dump(record, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    main()
