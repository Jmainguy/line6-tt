#!/usr/bin/env python3
"""Explicitly authorized 30-second TT-only capture; no playback or routing writes."""
import argparse
import array
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from check_effect_snapshot_boot import IDLE, IDENTITY

EXPECTED_ACTIVE = 'edb4097daeb5f90f88afee2adddf9262359fe52ed14bcc107ed783179d87d148'
FRAMES = 48000 * 30
CAPTURE = ['arecord', '-D', 'hw:TT,0', '-t', 'raw', '-f', 'S32_LE',
           '-c', '2', '-r', '48000', '-s', str(FRAMES)]


def pcm_summary(raw):
    if len(raw) % 8:
        raise ValueError('partial stereo frame')
    samples = array.array('i')
    if samples.itemsize != 4:
        raise ValueError('platform int is not 32 bits')
    samples.frombytes(raw)
    if sys.byteorder != 'little': samples.byteswap()
    return dict(frames=len(raw) // 8, complete_30_seconds=len(raw) == FRAMES * 8,
                sha256=hashlib.sha256(raw).hexdigest(),
                channels=[dict(peak_abs=max((abs(v) for v in samples[c::2]), default=0),
                               nonzero_samples=sum(v != 0 for v in samples[c::2]),
                               nonzero_low_byte_samples=sum((v & 255) != 0 for v in samples[c::2]))
                          for c in range(2)],
                clean_signal_proven=False)


def preflight(command, backup):
    if not IDLE.fullmatch(command('bridge-status')):
        raise ValueError('reboot not observed: bridge not idle')
    if command('build-id') != IDENTITY:
        raise ValueError('unexpected firmware identity')
    command('bridge-backup', str(backup))
    if hashlib.sha256(backup.read_bytes()).hexdigest() != EXPECTED_ACTIVE:
        raise ValueError('active image does not match ring candidate')
    command('audio-rings')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_directory', type=Path)
    parser.add_argument('--record-30-seconds', action='store_true', required=True)
    args = parser.parse_args()
    args.output_directory.mkdir()  # Refuse to overwrite earlier recordings/evidence.
    client = Path(__file__).resolve().parents[1] / 'target/release/line6-tt'
    record = dict(started=datetime.now(timezone.utc).isoformat(), commands=[],
                  client_sha256=hashlib.sha256(client.read_bytes()).hexdigest(),
                  recording_started=False, audio_acceptance=False)
    def command(*arguments):
        result = subprocess.run([str(client), *arguments], capture_output=True,
                                text=True, timeout=45)
        record['commands'].append(dict(arguments=arguments, stdout=result.stdout,
                                       stderr=result.stderr, exit_code=result.returncode))
        if result.returncode: raise ValueError(f'{arguments[0]} failed')
        return result.stdout.strip()
    try:
        preflight(command, args.output_directory / 'active-envelope.bin')
        command('i2s0-snapshot')
        raw_path = args.output_directory / 'guitar.s32le'
        with raw_path.open('xb') as output:
            record['recording_started'] = True
            print('Recording TT guitar input: 30 seconds; automatic stop.', flush=True)
            # Exact sample limit; timeout additionally kills a stalled recorder.
            result = subprocess.run(CAPTURE, stdout=output, stderr=subprocess.PIPE,
                                    timeout=35)
        record['capture'] = dict(command=CAPTURE, exit_code=result.returncode,
                                 stderr=result.stderr.decode(errors='replace'))
        print('Recording stopped.', flush=True)
        record['pcm'] = pcm_summary(raw_path.read_bytes())
        command('audio-rings')
        command('i2s0-snapshot')
        command('bridge-status')
        if result.returncode or not record['pcm']['complete_30_seconds']:
            raise ValueError('capture incomplete; inspect evidence')
    except Exception as error:
        record['error'] = str(error)
        raise
    finally:
        record['finished'] = datetime.now(timezone.utc).isoformat()
        (args.output_directory / 'report.json').write_text(json.dumps(record, indent=2) + '\n')


if __name__ == '__main__': main()
