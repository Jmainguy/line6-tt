"""Comparative AMPLIFi 75 bytes, explicitly NOT TT bootcode verification."""
import hashlib
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_comparative_loader_uses_header_count_not_constant_three():
    image = (ROOT / 'evidence/reference/third-party/amplifi75-spi-dump.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == (
        'eb77f24877761d9c90dbbd79b06227d00d1f4d9b80aa6ec48e79f7f2056eca33')
    assert image[0x1F08:0x1F0A] == bytes.fromhex('0b 69')
    # After each unencrypted element, load next descriptor offset, reload
    # count from header+0x10, increment index, compare, follow next offset.
    assert image[0x1F96:0x1FA8] == bytes.fromhex(
        '02 98 d9 f8 10 30 08 f1 01 08 03 90 43 45 03 99 c7 d8')
    # This pins a comparative implementation, NOT TT loader acceptance.
    for count in (1, 3, 4, 5):
        index = 0
        visited = []
        while index < count:
            visited.append(index)
            index += 1
        assert visited == list(range(count))


def test_comparative_chunk_and_byte_tail_instructions():
    image = (ROOT / 'evidence/reference/third-party/amplifi75-spi-dump.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == (
        'eb77f24877761d9c90dbbd79b06227d00d1f4d9b80aa6ec48e79f7f2056eca33')
    # R4=min(remaining,128); R2=R4; copy; subtract; advance destination.
    assert image[0x1F66:0x1F7A] == bytes.fromhex(
        '80 2d 34 bf 2c 46 80 24 22 46 00 f0 9e fb 2d 1b 0e d0 36 19')
    assert image[0x26B4:0x26B6] == bytes.fromhex('97 08')  # length >> 2
    assert image[0x2718:0x2720] == bytes.fromhex('bf 00 ba 42 40 f2 99 80')
    # Residual-byte store and exit comparison; not a rounded-up word store.
    assert image[0x2800:0x280E] == bytes.fromhex(
        'cd 5d 7b 1c 9a 42 c5 55 04 f0 03 04 21 d9')
    stock = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert struct.unpack_from('<I', stock, 0x20)[0] == 0
    # Arithmetic model of the observed chunk/remainder scheme, not emulation.
    for length in (1, 3, 4, 127, 128, 129, 0x843, 0x950, 0x27A0):
        left, copied = length, 0
        while left:
            chunk = min(left, 128)
            words, tail = divmod(chunk, 4)
            assert 0 <= tail < 4
            copied += words * 4 + tail
            left -= chunk
        assert copied == length
