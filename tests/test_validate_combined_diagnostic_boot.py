import sys
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import validate_combined_diagnostic_boot as module


@pytest.mark.parametrize('bus,device,status',[(1,98,module.IDLE),(1,99,'bridge_state=3'),
                                           (1,99,module.IDLE.replace('error=0','error=6'))])
def test_reject_unready_session(bus,device,status):
    with pytest.raises(ValueError):
        module.ready(dict(bus=str(bus),device=str(device)),status)


def test_new_idle_epoch_is_only_preflight():
    module.ready(dict(bus='1',device='99'),module.IDLE)
    with pytest.raises(ValueError):
        module.check_envelope(b'wrong firmware')


def test_old_epoch_never_reaches_diagnostic_or_storage(monkeypatch,tmp_path):
    client=tmp_path/'client'
    client.write_bytes(b'fixture')
    monkeypatch.setattr(module,'CLIENT_SHA',hashlib.sha256(b'fixture').hexdigest())
    monkeypatch.setattr(module,'collect',lambda:dict(bus='1',device='98'))
    calls=[]
    def run(args,**kwargs):
        calls.append(args[1:])
        return SimpleNamespace(returncode=0,stdout=module.IDLE,stderr='')
    monkeypatch.setattr(module.subprocess,'run',run)
    output=tmp_path/'report'
    with pytest.raises(ValueError,match='pre-restart'):
        module.validate(client,output)
    assert calls==[['bridge-status']]
    report=json.loads((output/'report.json').read_text())
    assert not report['complete'] and 'pre-restart' in report['error']


def test_new_epoch_wrong_image_stops_before_dsp(monkeypatch,tmp_path):
    client=tmp_path/'client'
    client.write_bytes(b'fixture')
    monkeypatch.setattr(module,'CLIENT_SHA',hashlib.sha256(b'fixture').hexdigest())
    monkeypatch.setattr(module,'collect',lambda:dict(bus='1',device='99'))
    calls=[]
    def run(args,**kwargs):
        calls.append(args[1:])
        if args[1]=='bridge-backup':
            Path(args[2]).write_bytes(b'not the candidate')
        return SimpleNamespace(returncode=0,stderr='',stdout={
            'bridge-status':module.IDLE,'monitor-health':module.HEALTH,
            'bridge-backup':'saved'}.get(args[1],''))
    monkeypatch.setattr(module.subprocess,'run',run)
    with pytest.raises(ValueError,match='physical envelope'):
        module.validate(client,tmp_path/'report')
    assert [c[0] for c in calls]==['bridge-status','monitor-health','bridge-backup']
