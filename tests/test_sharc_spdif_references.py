import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from sharc_spdif_references import analyze

def test_spdif_user_bit_ownership_and_bounded_direct_inventory():
    result=analyze((ROOT/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes())
    assert [(x['instruction']['address'],x['register_name']) for x in result['user_bit_banks']]==[
        (0x8cb97,'DITUSRBITA0'),(0x8cbac,'DITUSRBITB0')]
    assert (result['user_update_value']['address'],result['user_update_value']['immediate'])==(0x8cbb5,1)
    assert (result['user_update_write']['address'],result['user_update_write']['direct_address'],
      result['user_update_write']['direction'])==(0x8cbb6,0x24ef,'write')
    accesses=result['direct_spdif_src_accesses']
    assert len(accesses)==58
    by_name={}
    for access in accesses:
        by_name.setdefault(access['register_name'],[]).append(
          (access['instruction']['address'],access['instruction']['direction']))
    assert by_name['DITUSRUPD']==[(0x8cbb6,'write')]
    assert by_name['DIRCTL']==[(0x8cbda,'read'),(0x8cbdc,'write'),(0x8cbdf,'write'),
      (0x8cc12,'write')]
    assert by_name['DITCTL']==[(at,direction) for at,direction in (
      (0x8cbe6,'read'),(0x8cbe8,'write'),(0x8cbed,'read'),(0x8cbef,'write'),
      (0x8cc15,'read'),(0x8cc1a,'write'),(0x8cc1b,'read'),(0x8cc1e,'write'),
      (0x8cc2e,'read'),(0x8cc30,'write'),(0x8cc31,'read'),(0x8cc33,'write'),
      (0x8cc3f,'read'),(0x8cc42,'write'),(0x8cc46,'read'),(0x8cc48,'write'))]
    assert by_name['SRCCTL0']==[(0x8cf27,'write'),(0x8cf29,'write')]
    assert {name for name in by_name if name.startswith('DITCHAN')}=={
      'DITCHANA0','DITCHANA1','DITCHANA2','DITCHANA3','DITCHANA4','DITCHANA5',
      'DITCHANB0','DITCHANB1','DITCHANB2','DITCHANB3','DITCHANB4','DITCHANB5'}
    assert {name for name in by_name if name.startswith('PCG_')}=={
      'PCG_CTLA0','PCG_CTLA1','PCG_CTLB0','PCG_CTLB1','PCG_CTLC0','PCG_CTLC1',
      'PCG_CTLD0','PCG_CTLD1','PCG_PW1','PCG_PW2','PCG_SYNC1','PCG_SYNC2'}

def test_wrong_image_rejected():
    data=bytearray((ROOT/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes());data[-1]^=1
    with pytest.raises(ValueError,match='pinned'):analyze(bytes(data))
