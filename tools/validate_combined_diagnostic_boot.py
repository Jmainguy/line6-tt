"""Pinned AHW1/DTX1 postboot acquisition; read-only, no reset or PCM access."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from decode_dsp_tx_ring import decode_transcript
from snapshot_tt_host_audio import collect
from slot_bridge_v3 import validate_main_slot_envelope

CLIENT_SHA = '4a034e30f5076bd42a85a97eb2093be5b3838695856dd4e1b123260dd5767ce8'
ENVELOPE_SHA = 'dc296b65ee0fb1ed833e87f52e1b61ca322f672d93222bdbae25bc931cef388b'
IMAGE_SHA = '94a69154721b0c1ade9c3a466ccbf515239ec114e9dd720552f12f111a821942'
IDLE = 'bridge_state=0 error=0 total_length=0 next_packet=0 payload_crc=0x00000000'
HEALTH = 'cpuid=0x412fc231 aircr=0xfa050000 shcsr=0x00000000 ipsr=0x00000000'


def epoch(host):
    return int(host['bus']), int(host['device'])


def ready(host, status):
    if epoch(host) == (1,98):
        raise ValueError('pre-restart USB session remains present')
    if status.strip() != IDLE:
        raise ValueError('expected clean boot-idle state')


def check_envelope(data):
    if hashlib.sha256(data).hexdigest() != ENVELOPE_SHA:
        raise ValueError('physical envelope differs from combined candidate')
    if hashlib.sha256(validate_main_slot_envelope(data)).hexdigest() != IMAGE_SHA:
        raise ValueError('decoded MainCode differs from combined candidate')


def validate(client, output):
    if hashlib.sha256(client.read_bytes()).hexdigest() != CLIENT_SHA:
        raise ValueError('client differs from pinned release')
    output.mkdir(parents=True,exist_ok=False)
    report = dict(commands=[],complete=False,pcm_opened=False,firmware_written=False,
                  submission_authorized=False,audio_acceptance=False)
    def run(*args):
        result = subprocess.run([str(client),*map(str,args)],capture_output=True,text=True,timeout=35)
        report['commands'].append(dict(arguments=list(map(str,args)),stdout=result.stdout,
                                       stderr=result.stderr,exit_code=result.returncode))
        if result.returncode:
            raise ValueError(f'{args[0]} failed')
        return result.stdout.strip()
    def stable():
        host = collect()
        if epoch(host) != epoch(report['host_before']):
            raise ValueError('USB session changed during acquisition')
        return host
    try:
        report['host_before'] = collect()
        ready(report['host_before'],run('bridge-status'))
        if run('monitor-health') != HEALTH:
            raise ValueError('unexpected architectural health')
        backup = output/'active-envelope.bin'
        run('bridge-backup',backup)
        check_envelope(backup.read_bytes())
        stable()
        report['dsp_tx'] = decode_transcript(run('dsp-tx-snapshot'))
        stable()
        dump = output/'ahb.bin'
        run('ahb-dump',dump,'--confirm-ahb-word-firmware')
        data = dump.read_bytes()
        if len(data)!=8028 or data[:36]!=b'TTB3'+bytes(32) or data[548:551]!=bytes(3):
            raise ValueError('unexpected relocated idle state or padding')
        report['ahb_sha256'] = hashlib.sha256(data).hexdigest()
        run('audio-rings')
        if run('monitor-health') != HEALTH:
            raise ValueError('unexpected final health')
        ready(stable(),run('bridge-status'))
        report['host_after'] = stable()
        report['complete'] = True
    except Exception as error:
        report['error'] = str(error)
        raise
    finally:
        with (output/'report.json').open('x') as stream:
            json.dump(report,stream,indent=2)
            stream.write('\n')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    validate(Path(__file__).resolve().parents[1]/'target/release/line6-tt',parser.parse_args().output)
