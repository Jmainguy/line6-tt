import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from decode_preset_records import decode


def record(key, tag, payload=b''):
    prefix = struct.pack('<IH', key, tag)
    if tag in (4, 6):
        prefix += struct.pack('<I', len(payload))
    return prefix + payload


def test_all_supported_tags_and_exact_boundaries():
    parts = [record(0x80000004, 0)]
    parts += [record(0x80000005, tag, struct.pack('<I', 0xdeadbeef))
              for tag in (1, 2, 3, 7)]
    parts += [record(9, 4, b'abc\0'), record(8, 6, b'\xff\0\x01')]
    result = decode(b''.join(parts))
    offset = 0
    for part, decoded in zip(parts, result['records']):
        assert decoded['offset'] == offset
        offset += len(part)
        assert decoded['end'] == offset
    assert result['records'][4]['raw_u32'] == 0xdeadbeef
    assert result['records'][-1]['payload_hex'] == 'ff0001'
    assert not result['symbol_remapping_applied']
    assert not result['nesting_validated']
    assert not result['replay_authorized']


@pytest.mark.parametrize('tag,payload', [(0, b''), (1, b'1234'),
                         (2, b'1234'), (3, b'1234'), (7, b'1234'),
                         (4, b'hello\0'), (6, b'12345')])
def test_every_nonempty_truncation_rejected(tag, payload):
    data = record(123, tag, payload)
    for length in range(1, len(data)):
        with pytest.raises(ValueError):
            decode(data[:length])


def test_unknown_and_oversized_length():
    for tag in (5, 8, 255, 65535):
        with pytest.raises(ValueError, match='unsupported'):
            decode(record(0, tag))
    with pytest.raises(ValueError, match='truncated payload'):
        decode(struct.pack('<IHI', 0, 6, 0xffffffff))


def test_empty_variable_fields_and_empty_stream():
    assert decode(b'')['records'] == []
    assert len(decode(record(0, 4) + record(0, 6))['records']) == 2


def test_resource_limits(monkeypatch):
    monkeypatch.setattr('decode_preset_records.MAX_BYTES', 12)
    monkeypatch.setattr('decode_preset_records.MAX_RECORDS', 1)
    with pytest.raises(ValueError, match='size limit'):
        decode(b'x' * 13)
    with pytest.raises(ValueError, match='too many'):
        decode(record(0, 0) * 2)
