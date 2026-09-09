"""Stock prefix-parser execution versus deliberately bounded host decoding."""
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from amplifi_loader_elements import parse_primary_elements
from analyze_bluetooth_commands import analyze
from decode_iwrap_frame import decode

ROOT = Path(__file__).resolve().parents[1]


def stock():
    return (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()


def frame(payload, channel=255):
    return bytes([0xbf, channel, len(payload) >> 8, len(payload) & 255]) + payload + bytes([channel ^ 255])


def classify_stock(payload, declared_length):
    stock_bytes()  # Fail closed on a different firmware image.
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x10000000, 0x20000)
    uc.mem_map(0x10080000, 0xa000)
    uc.mem_map(0x20000000, 0x4000)
    for element in parse_primary_elements(stock()):
        uc.mem_write(element.destination, stock()[element.data_offset:element.data_offset + element.length])
    start, output = 0x10007000, 0x10007100
    uc.mem_write(start, payload + bytes(64))
    reads = []
    uc.hook_add(UC_HOOK_MEM_READ, lambda u, access, address, size, value, data:
                reads.append((address - start, size)) if start <= address < start + 64 else None)
    uc.reg_write(UC_ARM_REG_R0, start)
    uc.reg_write(UC_ARM_REG_R1, output)
    uc.reg_write(UC_ARM_REG_R2, declared_length)
    uc.reg_write(UC_ARM_REG_SP, 0x10007800)
    uc.reg_write(UC_ARM_REG_LR, 0x10001001)
    uc.emu_start(0x1000fae1, 0x10001000, count=5000)
    assert uc.reg_read(UC_ARM_REG_SP) == 0x10007800
    return uc.mem_read(output, 1)[0], reads


@pytest.mark.parametrize('index', range(16))
def test_complete_stock_prefixes_match_bounded_decoder(index):
    payload = analyze(stock())['event_prefixes'][index]['prefix'].encode('ascii')
    actual, _ = classify_stock(payload, len(payload))
    result = decode(frame(payload), stock())
    # Preserve stock table precedence if one prefix shadows another.
    assert result['event_index'] == actual


def test_stock_prefix_classifier_ignores_declared_length():
    event, reads = classify_stock(b'OK\r', 1)
    assert event == 0
    assert any(offset >= 1 for offset, size in reads)
    assert decode(frame(b'O'), stock())['event_index'] == 16


@pytest.mark.parametrize('bad', [b'', frame(b'OK\r')[:-1], frame(b'OK\r') + b'x',
                                    b'\xbf\xff\xfc\x00\x00', b'\xbe\xff\x00\x00\x00',
                                    b'\xbf\xff\x00\x00\x01'])
def test_reject_bad_frame(bad):
    with pytest.raises(ValueError):
        decode(bad, stock())


def test_maximum_data_payload_and_unknown_control():
    assert decode(frame(bytes(1023), 2), stock())['event_index'] == 17
    assert decode(frame(b''), stock())['event_index'] == 16
    with pytest.raises(ValueError):
        decode(frame(bytes(1024)), stock())
