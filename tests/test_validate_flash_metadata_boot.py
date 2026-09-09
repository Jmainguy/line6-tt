import hashlib
import json
from pathlib import Path
import subprocess
import struct
import sys
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import validate_flash_metadata_boot as probe


def test_epoch_and_idle_guards():
    with pytest.raises(ValueError):
        probe.ready(dict(bus='001', device='091'), probe.IDLE)
    for status in ['', probe.IDLE+'\n'+probe.IDLE,
                   probe.IDLE.replace('error=0', 'error=1')]:
        with pytest.raises(ValueError):
            probe.ready(dict(bus='1', device='92'), status)
    probe.ready(dict(bus='1', device='92'), probe.IDLE+'\n')


def test_raw_decode_is_not_capacity_authority():
    valid = 'raw=464c5331ef4013000000080001000000407a0010'
    parsed = probe.decode_raw(valid)
    assert parsed['cached_capacity_bytes'] == 524288
    assert not parsed['physical_capacity_verified']
    assert not parsed['placement_authorized']
    for raw in ['', valid+'\n'+valid, valid[:-2], valid+'00',
                valid.replace('464c5331', '464c5332'),
                valid.replace('ef401300', 'ef401301')]:
        with pytest.raises(ValueError):
            probe.decode_raw(raw)


@pytest.mark.parametrize('changed', [False, True])
def test_unbooted_or_nonidle_never_reaches_new_command(tmp_path, monkeypatch, changed):
    client = tmp_path/'client'
    client.write_bytes(b'test executable stand-in; never executed')
    monkeypatch.setattr(probe, 'CLIENT_SHA', hashlib.sha256(client.read_bytes()).hexdigest())
    monkeypatch.setattr(probe, 'collect', lambda: dict(bus='1', device='92' if changed else '91'))
    calls = []
    def run(args, **kwargs):
        calls.append(args[1:])
        return subprocess.CompletedProcess(args, 0, 'bridge_state=3 error=0', '')
    monkeypatch.setattr(probe.subprocess, 'run', run)
    output = tmp_path/'report'
    with pytest.raises(ValueError):
        probe.validate(client, output)
    assert calls == [['bridge-status']]
    report = json.loads((output/'report.json').read_text())
    assert not report['collection_complete'] and not report['firmware_written']
    assert 'error' in report


@pytest.mark.parametrize('fault', ['none', 'wrong_image', 'reconnect', 'timeout', 'bad_response'])
def test_full_collection_order_and_failure_boundaries(tmp_path, monkeypatch, fault):
    # A real CRC-valid saved image exercises envelope validation. All device
    # operations below are fakes; this test is not a hardware observation.
    stock = Path(__file__).resolve().parents[1]/'evidence/derived/l6ia/image-00-decoded.bin'
    payload = stock.read_bytes()
    envelope = struct.pack('<4I', 0x56112603, 0x02610000,
                           zlib.crc32(payload), len(payload)) + bytes(496) + payload
    client = tmp_path/'client'
    client.write_bytes(b'not executed')
    monkeypatch.setattr(probe, 'CLIENT_SHA', hashlib.sha256(client.read_bytes()).hexdigest())
    monkeypatch.setattr(probe, 'EXPECTED',
                        '0'*64 if fault == 'wrong_image' else hashlib.sha256(envelope).hexdigest())
    observations = []
    def host():
        observations.append(1)
        return dict(bus='1', device='93' if fault == 'reconnect' and len(observations)>1 else '92')
    monkeypatch.setattr(probe, 'collect', host)
    calls = []
    def run(args, **kwargs):
        command = args[1]
        calls.append(command)
        assert kwargs['timeout'] == 35
        if command == 'bridge-backup':
            Path(args[2]).write_bytes(envelope)
        if command == 'flash-metadata-snapshot' and fault == 'timeout':
            raise subprocess.TimeoutExpired(args, 35, output=b'partial')
        stdout = {'bridge-status': probe.IDLE,
                  'flash-metadata-snapshot': 'raw=464c5331ef4013000000080001000000407a0010'}
        if fault == 'bad_response':
            stdout['flash-metadata-snapshot'] = 'raw=00'
        return subprocess.CompletedProcess(args, 0, stdout.get(command, 'fixture response'), '')
    monkeypatch.setattr(probe.subprocess, 'run', run)
    output = tmp_path/'report'
    if fault == 'none':
        probe.validate(client, output)
    else:
        with pytest.raises((ValueError, subprocess.TimeoutExpired)):
            probe.validate(client, output)
    report = json.loads((output/'report.json').read_text())
    assert report['collection_complete'] == (fault == 'none')
    assert not report['audio_acceptance'] and not report['firmware_written']
    if fault in ('wrong_image', 'reconnect'):
        assert calls == ['bridge-status', 'bridge-backup']
    elif fault in ('timeout', 'bad_response'):
        assert calls == ['bridge-status', 'bridge-backup', 'monitor-health', 'flash-metadata-snapshot']
        assert 'error' in report
    else:
        assert calls == ['bridge-status', 'bridge-backup', 'monitor-health',
                         'flash-metadata-snapshot', 'audio-rings', 'monitor-health', 'bridge-status']
    if fault == 'timeout':
        assert report['commands'][-1]['error'] == 'observation timeout; command not retried'
        assert 'partial' in report['commands'][-1]['stdout']
