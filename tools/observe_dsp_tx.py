"""Five bounded metadata observations after known-good DTX1 boot; no PCM."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

from decode_dsp_tx_ring import decode_transcript
from snapshot_tt_host_audio import collect
from validate_dsp_tx_boot import CLIENT_SHA, IDLE


def observe(output):
    client = Path(__file__).resolve().parents[1] / 'target/release/line6-tt'
    if hashlib.sha256(client.read_bytes()).hexdigest() != CLIENT_SHA:
        raise ValueError('unexpected client')
    report = dict(samples=[], commands=[], controlled_stimulus=False,
                  pcm_opened=False, audio_recorded=False, submission_authorized=False)
    with output.open('x') as stream:
        def run(command):
            result = subprocess.run([str(client), command], capture_output=True,
                                    text=True, timeout=5)
            report['commands'].append(dict(command=command, stdout=result.stdout,
                stderr=result.stderr, exit_code=result.returncode))
            if result.returncode:
                raise ValueError(f'{command} failed')
            return result.stdout
        try:
            host = report['host_before'] = collect()
            # This execution epoch was validated in boot-check-02.
            if (int(host['bus']), int(host['device'])) != (1, 90):
                raise ValueError('new USB epoch requires candidate boot validation')
            if run('bridge-status').strip() != IDLE:
                raise ValueError('bridge is not idle')
            for i in range(5):
                if i:
                    time.sleep(0.25)
                raw = run('dsp-tx-snapshot')
                report['samples'].append(dict(time=datetime.now(timezone.utc).isoformat(),
                                              decoded=decode_transcript(raw)))
            run('monitor-health')
            if run('bridge-status').strip() != IDLE:
                raise ValueError('bridge state changed')
            report['host_after'] = collect()
            if (host['bus'], host['device']) != (report['host_after']['bus'], report['host_after']['device']):
                raise ValueError('USB epoch changed')
            report['counter_deltas_mod32'] = [
                [(b-a) & 0xffffffff for a, b in zip(
                    left['decoded']['raw_words'][4:], right['decoded']['raw_words'][4:])]
                for left, right in zip(report['samples'], report['samples'][1:])]
        except Exception as error:
            report['error'] = str(error)
            raise
        finally:
            json.dump(report, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    observe(parser.parse_args().output)
