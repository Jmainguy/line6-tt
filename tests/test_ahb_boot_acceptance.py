"""Offline rejection checks for pinned live AHB acceptance profile."""
import sys
from pathlib import Path
import pytest
import hashlib
import json
import subprocess

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from validate_service_audio_smoke import check_ahb_boot, check_ahb_code, IDLE
from amplifi_loader_elements import parse_primary_elements
import validate_service_audio_smoke as acceptance


def test_old_epoch_and_unbooted_transaction_rejected():
    with pytest.raises(ValueError,match='pre-restart'):
        check_ahb_boot({'bus':'1','device':'100'},IDLE)
    with pytest.raises(ValueError,match='fresh idle'):
        check_ahb_boot({'bus':'1','device':'101'},'bridge_state=3')
    check_ahb_boot({'bus':'1','device':'101'},IDLE)


def test_exact_live_code_required():
    image=(ROOT/'evidence/derived/firmware/phase6/ahb-monitor-candidate-v2-20260831/build1/image-00-decoded.bin').read_bytes()
    element=parse_primary_elements(image)[-1]
    offset=element.file_offset_for_runtime(0x200022c8)
    snapshot=bytearray(8028)
    snapshot[548:1040]=image[offset:offset+492]
    check_ahb_code(image,snapshot)
    for index in (548,1039):
        corrupt=snapshot.copy()
        corrupt[index]^=1
        with pytest.raises(ValueError,match='live AHB monitor'):
            check_ahb_code(image,corrupt)
    with pytest.raises(ValueError,match='incomplete'):
        check_ahb_code(image,snapshot[:-1])
    with pytest.raises(ValueError,match='unexpected AHB'):
        check_ahb_code(image+b'\0',snapshot)


@pytest.mark.parametrize('failure,expected_commands', [
    ('old_epoch',['bridge-status']),
    ('busy',['bridge-status']),
    ('health',['bridge-status','monitor-health']),
    ('image',['bridge-status','monitor-health','bridge-status','bridge-backup']),
    ('code',['bridge-status','monitor-health','bridge-status','bridge-backup','ahb-dump']),
])
@pytest.mark.parametrize('callback',[False,True])
def test_preflight_stops_without_opening_pcm(tmp_path,monkeypatch,failure,expected_commands,callback):
    client=tmp_path/'client'
    client.write_bytes(b'not executable: tests intercept every invocation')
    monkeypatch.setattr(acceptance,'CALLBACK_CLIENT_SHA' if callback else 'CLIENT_SHA',hashlib.sha256(client.read_bytes()).hexdigest())
    old_device=101 if callback else 100
    monkeypatch.setattr(acceptance,'collect',lambda:dict(bus='1',device=str(old_device if failure=='old_epoch' else old_device+1)))
    original_read=Path.read_text
    def read_text(path,*args,**kwargs):
        if str(path).startswith('/proc/asound/TT/'):
            return 'state: RUNNING\n' if failure=='busy' else 'closed\n'
        return original_read(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',read_text)
    def no_pcm(*args,**kwargs):
        raise AssertionError('preflight failure must not start an audio process')
    monkeypatch.setattr(acceptance.subprocess,'Popen',no_pcm)
    calls=[]
    def run(args,**kwargs):
        command=args[1]
        calls.append(command)
        if command=='bridge-status': result=IDLE
        elif command=='monitor-health': result='bad health' if failure=='health' else acceptance.HEALTH
        elif command=='bridge-backup':
            if failure=='image':
                raw=(ROOT/'evidence/derived/firmware/phase6/ahb-monitor-candidate-v2-20260831/preinstall-active-envelope.bin').read_bytes()
            else:
                import zlib,struct
                folder='callback-monitor-candidate-20260831' if callback else 'ahb-monitor-candidate-v2-20260831'
                image=(ROOT/'evidence/derived/firmware/phase6'/folder/'build1/image-00-decoded.bin').read_bytes()
                raw=struct.pack('<4I',0x56112603,0x02610000,zlib.crc32(image),len(image))+bytes(496)+image
                assert hashlib.sha256(raw).hexdigest()==(acceptance.CALLBACK_ENVELOPE_SHA if callback else acceptance.AHB_ENVELOPE_SHA)
            Path(args[2]).write_bytes(raw)
            result='backup saved'
        elif command=='ahb-dump':
            Path(args[2]).write_bytes(bytes(8028))
            result='dump saved'
        else: raise AssertionError(f'unexpected command: {command}')
        return subprocess.CompletedProcess(args,0,result,'')
    monkeypatch.setattr(acceptance.subprocess,'run',run)
    output=tmp_path/'evidence'
    with pytest.raises(ValueError):
        acceptance.validate(client,output,ahb_monitor=True,callback=callback)
    report=json.loads((output/'report.json').read_text())
    assert calls==expected_commands
    assert not report['complete'] and report['error']
    assert report['processes']==[] and not report['firmware_written']


def test_callback_profile_bytes_and_bounds():
    import struct
    image=(ROOT/'evidence/derived/firmware/phase6/callback-monitor-candidate-20260831/build1/image-00-decoded.bin').read_bytes()
    element=parse_primary_elements(image)[-1]
    offset=element.file_offset_for_runtime(0x200022c8)
    snapshot=bytearray(8028)
    snapshot[548:1040]=image[offset:offset+492]
    check_ahb_code(image,snapshot,callback=True)
    with pytest.raises(ValueError,match='unexpected AHB'):
        check_ahb_code(image,snapshot)
    with pytest.raises(ValueError,match='pre-restart'):
        check_ahb_boot({'bus':'1','device':'101'},IDLE,callback=True)
    for count in (0,1,8,9,255):
        raw=struct.pack('<17I',count,*([0xdeadbeef]*16))
        result=acceptance.decode_callbacks(raw)
        assert result['count']==count and result['count_within_capacity']==(count<=8)
        assert len(result['callbacks'])==len(result['objects'])==8
        assert not result['binding_authorized'] and not result['pointers_followed']
    for raw in (bytes(67),bytes(69),struct.pack('<17I',256,*([0]*16))):
        with pytest.raises(ValueError):acceptance.decode_callbacks(raw)
