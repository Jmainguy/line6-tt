#!/usr/bin/env python3
"""Bounded observation of existing TT streams; never opens PCM or records sound."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from snapshot_tt_host_audio import collect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    client = Path(__file__).resolve().parents[1] / 'target/release/line6-tt'
    report = dict(started=datetime.now(timezone.utc).isoformat(), observations=[],
                  client_sha256=hashlib.sha256(client.read_bytes()).hexdigest(),
                  controlled_stimulus=False, pcm_opened=False, audio_recorded=False)
    with args.output.open('x') as output:
        try:
            # Only use after the exact ring candidate's boot validation.
            for _ in range(3):
                observation = dict(time=datetime.now(timezone.utc).isoformat(),
                                   host=collect(), commands=[])
                report['observations'].append(observation)
                for command in ('audio-rings', 'i2s0-snapshot', 'bridge-status'):
                    result = subprocess.run([str(client), command], capture_output=True,
                                            text=True, timeout=35)
                    observation['commands'].append(dict(command=command,
                        stdout=result.stdout, stderr=result.stderr, exit_code=result.returncode))
                    if result.returncode: raise ValueError(f'{command} failed')
        except Exception as error:
            report['error'] = str(error)
            raise
        finally:
            report['finished'] = datetime.now(timezone.utc).isoformat()
            json.dump(report, output, indent=2)
            output.write('\n')


if __name__ == '__main__': main()
