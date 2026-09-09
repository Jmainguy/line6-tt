"""Pinned SWV1 firmware short duplex check; discard PCM, never flash or reset."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import struct

from snapshot_tt_host_audio import collect
from slot_bridge_v3 import validate_main_slot_envelope
from validate_combined_diagnostic_boot import HEALTH, IDLE
from amplifi_loader_elements import parse_primary_elements

CLIENT_SHA = 'd6b1894c368ee026c8960956a4419806381d6f5f86ee1348ab7967919215bac6'
ENVELOPE_SHA = '943827f714997a2143a7e396e41486bd14643aec53deea7db311aef8adcadce9'
IMAGE_SHA = 'a131b3625729c5b84e420720719b27d07086711ec797db7b1a56796ca2b7d772'
AHB_ENVELOPE_SHA = '32091a6eba958272e8d5e8f0ec73d06b1b72d2274b5f700c90b39aafb4919b46'
AHB_IMAGE_SHA = 'b9ae485d95798da871e8c59ab999e0aee0f52ac937632ee2c2ead71607e7fe4c'
CALLBACK_CLIENT_SHA = '62f1a03d90898bfd5fdcae9524ec46e3af4be632d22b0963ef48b6b0624d0f40'
CALLBACK_ENVELOPE_SHA = 'efbb164a2d791f534ea97b6fd423ccf068d2f7578d7da93781d80dc6dee99f00'
CALLBACK_IMAGE_SHA = '69be6ac8aeb03aca4d68901f6fc784a21a2fe3edd59a573ba0e6d97e6150f725'


def check_ahb_boot(host, status, *, callback=False):
    if (int(host['bus']), int(host['device'])) == (1, 101 if callback else 100):
        raise ValueError('pre-restart USB session still present')
    if status.strip() != IDLE:
        raise ValueError('expected fresh idle bridge')


def check_ahb_code(image, snapshot, *, callback=False):
    if hashlib.sha256(image).hexdigest() != (CALLBACK_IMAGE_SHA if callback else AHB_IMAGE_SHA):
        raise ValueError('unexpected AHB executable image')
    if len(snapshot) != 8028:
        raise ValueError('incomplete AHB snapshot')
    element = next(e for e in parse_primary_elements(image)
                   if e.destination <= 0x200022c8 and e.runtime_end >= 0x200024b4)
    offset = element.file_offset_for_runtime(0x200022c8)
    if snapshot[548:1040] != image[offset:offset+492]:
        raise ValueError('live AHB monitor bytes differ from candidate')


def decode_callbacks(raw):
    if len(raw) != 68:
        raise ValueError('incomplete callback snapshot')
    words = struct.unpack('<17I', raw)
    if words[0] > 255:
        raise ValueError('callback count is not a byte')
    return dict(count=words[0], count_within_capacity=words[0] <= 8,
                callbacks=[f'0x{x:08x}' for x in words[1:9]],
                objects=[f'0x{x:08x}' for x in words[9:17]],
                atomic=False, binding_authorized=False, pointers_followed=False)


def validate(client, output, *, ahb_monitor=False, callback=False):
    ahb_monitor = ahb_monitor or callback
    if hashlib.sha256(client.read_bytes()).hexdigest() != (CALLBACK_CLIENT_SHA if callback else CLIENT_SHA):
        raise ValueError('unexpected client executable')
    output.mkdir(parents=True, exist_ok=False)
    report = dict(complete=False, commands=[], processes=[], pcm_retained=False,
                  firmware_written=False, dsp_submitted=False,
                  analog_acceptance=False, clean_path_proven=False)
    report['ahb_monitor_profile'] = ahb_monitor
    report['callback_profile'] = callback
    processes = []

    def status():
        return {name: Path(f'/proc/asound/TT/pcm0{name}/sub0/status').read_text()
                for name in ('p', 'c')}

    def run(*args):
        result = subprocess.run([str(client), *map(str, args)], capture_output=True,
                                text=True, timeout=35)
        report['commands'].append(dict(args=list(map(str, args)), stdout=result.stdout,
                                       stderr=result.stderr, exit_code=result.returncode))
        if result.returncode:
            raise ValueError(f'{args[0]} failed')
        return result.stdout.strip()

    def health():
        if run('monitor-health') != HEALTH or run('bridge-status') != IDLE:
            raise ValueError('expected clean health and idle bridge')

    def stable():
        current = collect()
        if (current['bus'], current['device']) != (report['host_before']['bus'], report['host_before']['device']):
            raise ValueError('USB epoch changed')
        return current

    def callbacks(label):
        path = output / f'callbacks-{label}.bin'
        run('callback-dump', path, '--confirm-callback-word-firmware')
        raw = path.read_bytes()
        report[f'callbacks_{label}'] = dict(decode_callbacks(raw), sha256=hashlib.sha256(raw).hexdigest())

    try:
        report['host_before'] = collect()
        if ahb_monitor:
            check_ahb_boot(report['host_before'],run('bridge-status'),callback=callback)
        report['pcm_before'] = status()
        if any(value.strip() != 'closed' for value in report['pcm_before'].values()):
            raise ValueError('TT PCM already in use')
        health()
        backup = output / 'active-envelope.bin'
        run('bridge-backup', backup)
        raw = backup.read_bytes()
        image = validate_main_slot_envelope(raw)
        if hashlib.sha256(raw).hexdigest() != (CALLBACK_ENVELOPE_SHA if callback else AHB_ENVELOPE_SHA if ahb_monitor else ENVELOPE_SHA) or hashlib.sha256(image).hexdigest() != (CALLBACK_IMAGE_SHA if callback else AHB_IMAGE_SHA if ahb_monitor else IMAGE_SHA):
            raise ValueError('installed envelope differs from SWV1 candidate')
        if ahb_monitor:
            dump = output/'ahb-before.bin'
            run('ahb-dump',dump,'--confirm-ahb-word-firmware')
            check_ahb_code(image,dump.read_bytes(),callback=callback)
        if callback:
            callbacks('before')
        stable()
        for program, device_file in (('aplay', '/dev/zero'), ('arecord', '/dev/null')):
            args = [program, '-D', 'hw:TT,0', '-t', 'raw', '-f', 'S32_LE',
                    '-c', '2', '-r', '48000', '-d', '20', device_file]
            child = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            processes.append(child)
            report['processes'].append(dict(args=args, pid=child.pid))
        deadline = time.monotonic() + 3
        while True:
            active = status()
            if all('state: RUNNING' in text for text in active.values()):
                break
            if time.monotonic() >= deadline or any(p.poll() is not None for p in processes):
                raise ValueError('both PCM streams did not start')
            time.sleep(0.05)
        report['pcm_during_before'] = active
        report['rings_during'] = run('audio-rings')
        report['dtx_during'] = run('dsp-tx-snapshot')
        snapshot = output / 'service-during.bin'
        run('service-dump', snapshot, '--confirm-service-word-firmware')
        data = snapshot.read_bytes()
        if len(data) != 2404:
            raise ValueError('incomplete service snapshot')
        report['service_sha256'] = hashlib.sha256(data).hexdigest()
        if callback:
            callbacks('during')
        report['pcm_during_after'] = status()
        if any('state: RUNNING' not in text for text in report['pcm_during_after'].values()):
            raise ValueError('PCM not running after diagnostics')
        health()
        stable()
        for child, record in zip(processes, report['processes']):
            stdout, stderr = child.communicate(timeout=25)
            record.update(stdout=stdout, stderr=stderr, exit_code=child.returncode)
            if child.returncode or any(word in stderr.lower() for word in ('underrun', 'overrun', 'xrun')):
                raise ValueError('audio process failure or reported XRUN')
        report['pcm_after'] = status()
        if any(text.strip() != 'closed' for text in report['pcm_after'].values()):
            raise ValueError('PCM streams did not close')
        health()
        report['host_after'] = stable()
        if ahb_monitor:
            dump = output/'ahb-after.bin'
            run('ahb-dump',dump,'--confirm-ahb-word-firmware')
            check_ahb_code(image,dump.read_bytes(),callback=callback)
            if callback:
                callbacks('after')
            health()
            stable()
        report['complete'] = True
    except Exception as error:
        report['error'] = str(error)
        raise
    finally:
        for child, record in zip(processes, report['processes']):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
            if 'exit_code' not in record:
                stdout, stderr = child.communicate(timeout=3)
                record.update(stdout=stdout, stderr=stderr, exit_code=child.returncode)
        with (output / 'report.json').open('x') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--ahb-monitor', action='store_true', help='require pinned AHB-code candidate, new boot and exact live code bytes')
    parser.add_argument('--callback', action='store_true', help='require pinned CBR1 candidate and collect bounded callback records before/during/after audio')
    args = parser.parse_args()
    validate(Path(__file__).resolve().parents[1] / 'target/release/line6-tt', args.output, ahb_monitor=args.ahb_monitor,callback=args.callback)
