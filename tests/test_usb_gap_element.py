"""Sparse geometry checks, explicitly not an actual TT loader emulator."""
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'tests'))
from probe_usb_gap_element import append_for_offline_test, START, END
from amplifi_loader_elements import parse_primary_elements
from amplifi_firmware import validate_image
from test_reader_flush_arm import build


@pytest.mark.parametrize('size', [1, 3, 4, 127, 128, 129, 580, 896])
def test_fourth_element_exact_preservation(size):
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    payload = bytes(i % 251 for i in range(size))
    result = append_for_offline_test(stock, payload)
    assert result == append_for_offline_test(stock, payload)
    validate_image(result)
    before, after = parse_primary_elements(stock), parse_primary_elements(result)
    assert after[:3] == before and len(after) == 4
    assert after[3].length == size and after[3].destination == START
    assert result[after[3].data_offset:after[3].data_end] == payload
    insertion, delta = before[-1].data_end, 12 + size
    allowed = set(range(4, 12)) | set(range(0x10, 0x14))
    for offset, byte in enumerate(stock):
        shifted = offset + (delta if offset >= insertion else 0)
        if offset not in allowed:
            assert result[shifted] == byte
    assert len(result) == len(stock) + delta
    # Inspect destination intervals, not a giant zero-filled bridge through RAM.
    for element in after:
        for a, b in ((0x20004000, 0x2000C000), (0x2000C800, 0x2000D480),
                     (0x2000D800, 0x20010000)):
            assert element.runtime_end <= a or element.destination >= b


def test_actual_flush_sections_in_memory(tmp_path):
    directory = build(tmp_path/'flush', 'reader-flush-usb-gap-probe.ld')
    code = (directory/'probe').read_bytes()
    state = (directory/'flush_state').read_bytes()
    payload = code + bytes((-len(code)) % 4) + state
    assert len(payload) == 580 and state == bytes(36)
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    result = append_for_offline_test(stock, payload)
    assert len(result)-len(stock) == 592
    assert parse_primary_elements(result)[-1].runtime_end == 0x2000D6C4
    assert struct.unpack_from('<I', result, 0x10)[0] == 4


def test_rejects_unbounded_and_wrong_stock():
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    for payload in (b'', bytes(END-START+1)):
        with pytest.raises(ValueError, match='fit'):
            append_for_offline_test(stock, payload)
    with pytest.raises(ValueError, match='pinned'):
        append_for_offline_test(stock[:-1], b'x')
