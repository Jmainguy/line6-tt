import struct
import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from probe_ahb_element_extension import extend_for_offline_test, START, END
from amplifi_loader_elements import parse_primary_elements
from amplifi_firmware import validate_image


@pytest.fixture(params=['evidence/derived/l6ia/image-00-decoded.bin',
                       'evidence/acquisitions/u6-20260831/installed-flash-page-v5-image-00.bin'])
def stock(request):
    return (ROOT / request.param).read_bytes()


@pytest.mark.parametrize('size', [1, 268, END - START])
def test_extension_preserves_exact_stock_regions(stock, size):
    payload = bytes(i % 251 for i in range(size))
    result = extend_for_offline_test(stock, payload)
    assert result == extend_for_offline_test(stock, payload)
    validate_image(result)
    before = parse_primary_elements(stock)
    after = parse_primary_elements(result)
    last = before[-1]
    delta = size + 1
    assert len(result) == len(stock) + delta
    assert after[:2] == before[:2]
    assert after[-1].runtime_end == START + size
    assert result[last.data_end:last.data_end + delta] == b'\0' + payload
    # Every old byte must survive at its shifted position except exactly the
    # primary split/CRC and the last descriptor's length/next fields.
    allowed = set(range(4, 12)) | set(range(last.descriptor_offset, last.descriptor_offset + 4))
    allowed |= set(range(last.descriptor_offset + 8, last.descriptor_offset + 12))
    for offset, value in enumerate(stock):
        shifted = offset + (delta if offset >= last.data_end else 0)
        if offset not in allowed:
            assert result[shifted] == value
    split = struct.unpack_from('<I', stock, 4)[0]
    assert result[split + delta:] == stock[split:]


def test_reject_unknown_or_unbounded_inputs(stock):
    for payload in (b'', bytes(END - START + 1)):
        with pytest.raises(ValueError, match='fit'):
            extend_for_offline_test(stock, payload)
    with pytest.raises(ValueError, match='pinned'):
        extend_for_offline_test(stock[:-1], b'x')
