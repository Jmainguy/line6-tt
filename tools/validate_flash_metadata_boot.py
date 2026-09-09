"""Bounded FLS1 postboot collection. No reset, flash writes, or PCM access."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from snapshot_tt_host_audio import collect
from slot_bridge_v3 import validate_main_slot_envelope

EXPECTED = '6913809f0264c16e477219a5b3a84cd2f1676716df538f0ace5490c63e5a7bae'
CLIENT_SHA = 'e73c255d9ba61af7ef0e572426600d4ccc04a097622a83f567982a8663b0299e'
IDLE = 'bridge_state=0 error=0 total_length=0 next_packet=0 payload_crc=0x00000000'


def epoch(host):
    return int(host['bus']), int(host['device'])


def ready(host, status):
    if epoch(host) == (1, 91):
        raise ValueError('pre-reboot enumeration still present')
    if status.strip() != IDLE:
        raise ValueError('bridge is not clean boot-idle')


def decode_raw(stdout):
    rows = [line for line in stdout.splitlines() if line.startswith('raw=')]
    if len(rows) != 1 or not re.fullmatch(r'raw=[0-9a-f]{40}', rows[0]):
        raise ValueError('expected exactly one 20-byte raw FLS1 record')
    wire = bytes.fromhex(rows[0][4:])
    if wire[:4] != b'FLS1' or wire[7] or wire[13:16] != bytes(3):
        raise ValueError('FLS1 magic/padding mismatch')
    return dict(raw_hex=wire.hex(), cached_jedec_hex=wire[4:7].hex(),
                cached_capacity_bytes=int.from_bytes(wire[8:12], 'little'),
                software_mode=wire[12],
                backend_pointer=int.from_bytes(wire[16:20], 'little'),
                atomic=False, placement_authorized=False,
                physical_capacity_verified=False)


def validate(client, output):
    if hashlib.sha256(client.read_bytes()).hexdigest() != CLIENT_SHA:
        raise ValueError('client differs from audited release')
    output.mkdir(exist_ok=False)
    report = dict(commands=[], collection_complete=False, audio_acceptance=False,
                  pcm_opened=False, firmware_written=False)

    def run(*arguments):
        row = dict(arguments=list(map(str, arguments)))
        report['commands'].append(row)
        try:
            result = subprocess.run([str(client), *row['arguments']],
                capture_output=True, text=True, timeout=35)
        except subprocess.TimeoutExpired as error:
            row['error'] = 'observation timeout; command not retried'
            row['stdout'] = str(error.stdout or '')
            row['stderr'] = str(error.stderr or '')
            raise
        row.update(stdout=result.stdout, stderr=result.stderr, exit_code=result.returncode)
        if result.returncode:
            raise ValueError(f'{arguments[0]} failed')
        return result.stdout

    def stable():
        host = collect()
        if epoch(host) != epoch(report['host_before']):
            raise ValueError('USB enumeration changed during collection')
        return host

    try:
        report['host_before'] = collect()
        ready(report['host_before'], run('bridge-status'))
        backup = output/'active-envelope.bin'
        run('bridge-backup', backup)
        data = backup.read_bytes()
        validate_main_slot_envelope(data)
        report['active_sha256'] = hashlib.sha256(data).hexdigest()
        if report['active_sha256'] != EXPECTED:
            raise ValueError('active image differs from FLS1 candidate')
        stable()
        run('monitor-health')
        stable()
        report['flash_metadata'] = decode_raw(run('flash-metadata-snapshot',
                                                '--confirm-flash-metadata-firmware'))
        run('audio-rings')
        run('monitor-health')
        ready(stable(), run('bridge-status'))
        report['host_after'] = stable()
        # Successful command collection is not audio or firmware acceptance.
        report['collection_complete'] = True
    except Exception as error:
        report['error'] = str(error)
        raise
    finally:
        with (output/'report.json').open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    validate(Path(__file__).resolve().parents[1]/'target/release/line6-tt', args.output)
