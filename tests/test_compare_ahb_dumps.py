import struct
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from compare_ahb_dumps import compare, SIZE


def test_stable_zeros_do_not_authorize_placement():
    result = compare(bytes(SIZE),bytes(SIZE))
    assert result['identical'] and not result['changed_words']
    assert not result['placement_authorized'] and not result['acquisitions_atomic']
    assert result['before_nonzero_bytes'] == result['after_nonzero_bytes'] == 0


def test_first_and_last_word_addresses_and_byte_order():
    before,after = bytearray(SIZE),bytearray(SIZE)
    struct.pack_into('<I',before,0,0xdeadbeef)
    struct.pack_into('<I',after,SIZE-4,0x12345678)
    result = compare(before,after)
    assert result['changed_words'] == [dict(address=0x200020a4,before=0xdeadbeef,after=0),
                                      dict(address=0x20003ffc,before=0,after=0x12345678)]
    assert result['end'] == 0x20004000
    assert result['before_nonzero_bytes'] == result['after_nonzero_bytes'] == 4
    assert result['before_sha256'] != result['after_sha256']


@pytest.mark.parametrize('length',[0,SIZE-1,SIZE+1])
def test_reject_partial_or_overlong_acquisition(length):
    with pytest.raises(ValueError):
        compare(bytes(length),bytes(SIZE))
    with pytest.raises(ValueError):
        compare(bytes(SIZE),bytes(length))
