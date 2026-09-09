"""Exact stock image correction scope; no image written or installed."""
import hashlib
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements
from probe_prime_corrections import PATCHES, correct_for_offline_test
from probe_prime_corrections import compose_with_extension_for_offline_test
from probe_spifi_tail import extend_for_offline_test, START, END


def stock_image():
    return (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()


def test_exact_corrections_and_restore():
    stock = stock_image()
    result = correct_for_offline_test(stock)
    assert result == correct_for_offline_test(stock)
    validate_image(result)
    allowed = set(range(8, 12))
    restored = bytearray(result)
    for address, before, after in PATCHES:
        element = next(e for e in parse_primary_elements(stock)
                       if e.destination <= address < e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        assert result[offset:offset + 4] == after
        restored[offset:offset + 4] = before
        allowed.update(range(offset, offset + 4))
    restored[8:12] = stock[8:12]
    assert bytes(restored) == stock
    assert {i for i, (a, b) in enumerate(zip(stock, result)) if a != b} <= allowed
    split = struct.unpack_from('<I', stock, 4)[0]
    assert result[split:] == stock[split:]
    assert len(result) == len(stock)
    assert hashlib.sha256(result).digest() != hashlib.sha256(stock).digest()
    with pytest.raises(ValueError, match='pinned'):
        correct_for_offline_test(result)


@pytest.mark.parametrize('offset', [0, 8, 0x34, 0x5000, -1])
def test_reject_modified_input(offset):
    stock = bytearray(stock_image())
    stock[offset] ^= 1
    with pytest.raises(ValueError, match='pinned'):
        correct_for_offline_test(bytes(stock))


@pytest.mark.parametrize('size', [1, 255, 256, 257, END - START])
def test_composition_preserves_both_transforms(size):
    stock = stock_image()
    payload = bytes(i % 251 for i in range(size))
    result = compose_with_extension_for_offline_test(stock, payload)
    assert result == compose_with_extension_for_offline_test(stock, payload)
    corrected = correct_for_offline_test(stock)
    extended = extend_for_offline_test(stock, payload)
    split = struct.unpack_from('<I', stock, 4)[0]
    assert result[0x34:split] == corrected[0x34:split]
    assert result[8:12] == corrected[8:12]
    assert result[0x24:0x2c] == extended[0x24:0x2c]
    assert result[split:] == extended[split:]
    assert len(result) == len(extended)
    validate_image(result)
    with pytest.raises(ValueError, match='pinned'):
        compose_with_extension_for_offline_test(result, payload)


@pytest.mark.parametrize('payload', [b'', bytes(END - START + 1)])
def test_composition_rejects_invalid_payload(payload):
    with pytest.raises(ValueError, match='payload'):
        compose_with_extension_for_offline_test(stock_image(), payload)
