import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from sharc_sport_dma_references import analyze


def test_real_i_register_sport_dma_references():
    data=(ROOT/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes()
    result=analyze(data)
    assert [(x['instruction']['address'],x['instruction']['ureg_name'],x['register_base'],x['channel'])
        for x in result['base_loads']]==[
        (0x8cdca,'I4',0xc40,'SPORT0A'),(0x8cdcc,'I4',0xc44,'SPORT0B'),
        (0x8cde6,'I4',0xc48,'SPORT1A'),(0x8cde9,'I4',0xc4c,'SPORT1B'),
        (0x8cdec,'I4',0x440,'SPORT2A'),(0x8cdef,'I4',0x448,'SPORT3A'),
        (0x8cdf2,'I4',0x840,'SPORT4A'),(0x8cdf5,'I4',0x844,'SPORT4B')]
    read=result['common_parameter_read']
    assert (read['address'],read['index'],read['modify'],read['direction'])==(0x8cdce,4,5,'read')
    assert [x['address'] for x in result['direct_delayed_branches']]==[
        0x8cde8,0x8cdeb,0x8cdee,0x8cdf1,0x8cdf4]


def test_wrong_image_rejected():
    data=bytearray((ROOT/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes());data[-1]^=1
    with pytest.raises(ValueError,match='pinned'):analyze(bytes(data))
