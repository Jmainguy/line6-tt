"""One bounded postboot read-only check; never reset, flash, or open PCM."""
import hashlib
import json
from pathlib import Path
import subprocess

from decode_dsp_tx_ring import decode_transcript
from snapshot_tt_host_audio import collect

EXPECTED = 'e939fbf13486c5c61dfdc046b97f138e7a85652a9acd47972e885db79986a196'
CLIENT_SHA = '24914f41bf1dd6687d7083d44e437182aed48bf6bcc84a50e25a4546d7ab8121'
IDLE = 'bridge_state=0 error=0 total_length=0 next_packet=0 payload_crc=0x00000000'


def ready(host, status):
    if (int(host['bus']), int(host['device'])) == (1, 89):
        raise ValueError('pre-reboot USB enumeration still present')
    if status.strip() != IDLE:
        raise ValueError('bridge has not returned to clean boot-idle state')


def validate(client, output):
    if hashlib.sha256(client.read_bytes()).hexdigest() != CLIENT_SHA:
        raise ValueError('client differs from audited release')
    output.mkdir(exist_ok=False)
    report = dict(commands=[], complete=False, audio_acceptance=False,
                  pcm_opened=False, firmware_written=False)

    def run(*arguments):
        result = subprocess.run([str(client), *map(str, arguments)],
                                capture_output=True, text=True, timeout=35)
        report['commands'].append(dict(arguments=list(map(str, arguments)),
            stdout=result.stdout, stderr=result.stderr, exit_code=result.returncode))
        if result.returncode:
            raise ValueError(f'{arguments[0]} failed')
        return result.stdout

    try:
        report['host_before'] = collect()
        ready(report['host_before'], run('bridge-status'))
        backup = output / 'active-envelope.bin'
        run('bridge-backup', backup)
        report['active_sha256'] = hashlib.sha256(backup.read_bytes()).hexdigest()
        if report['active_sha256'] != EXPECTED:
            raise ValueError('active image differs from DSP snapshot candidate')
        host = collect()
        if (host['bus'], host['device']) != (report['host_before']['bus'], report['host_before']['device']):
            raise ValueError('USB enumeration changed during preflight')
        run('monitor-health')
        raw = run('dsp-tx-snapshot')
        report['dsp_tx'] = decode_transcript(raw)
        run('audio-rings')
        run('monitor-health')
        ready(host, run('bridge-status'))
        report['host_after'] = collect()
        if (host['bus'], host['device']) != (report['host_after']['bus'], report['host_after']['device']):
            raise ValueError('USB enumeration changed during validation')
        # Transport collection only: health/audio fields still need review.
        report['complete'] = True
    except Exception as error:
        report['error'] = str(error)
        raise
    finally:
        with (output / 'report.json').open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    validate(Path(__file__).resolve().parents[1] / 'target/release/line6-tt', args.output)
