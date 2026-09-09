import importlib.util
from pathlib import Path
import pytest
SPEC=importlib.util.spec_from_file_location('capacity',Path(__file__).resolve().parents[1]/'tools/audit_phase6_code_capacity.py')
M=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(M)

def test_capacity_and_collisions(tmp_path,monkeypatch):
    base,extra=tmp_path/'base',tmp_path/'extra'
    base.write_bytes(b'base');extra.write_bytes(b'extra')
    listings={str(base):f'.a 100 {M.START}\n.b 200 {M.START+200}\n',
              str(extra):f'.new 12000 {M.START}\n'}
    monkeypatch.setattr(M.subprocess,'check_output',lambda args,**kw:listings[args[-1]])
    result=M.audit(base,extra)
    assert result['base_free_bytes']==11732 and result['additive_deficit_bytes']==268
    assert result['base_gaps'][0]['bytes']==100
    assert [x['bytes'] for x in result['collisions']]==[100,200]
    assert result['replacement_credit_bytes']==0 and not result['placement_authorized']

@pytest.mark.parametrize('listing',[f'.a 8 {M.END-4}\n',f'.a 100 {M.START}\n.b 10 {M.START+50}\n'])
def test_reject_invalid_regions(monkeypatch,listing):
    monkeypatch.setattr(M.subprocess,'check_output',lambda *a,**kw:listing)
    with pytest.raises(ValueError):M.sections('example.elf')
