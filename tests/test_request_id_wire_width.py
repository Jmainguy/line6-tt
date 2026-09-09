"""Pinned LPC-side ID handling only; no DSP echo proof."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_lpc_full_word_store_receive_and_equality():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)
    def raw(address, length):
        element = next(e for e in elements if e.destination <= address
                       and address + length <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset + length]
    # Original r1 is stored without masking; eight-byte header sent.
    assert raw(0x100824AA, 8) == bytes.fromhex('01 91 00 93 08 22 04 46')
    # Header word 0 copied to normalized record; sign test is on word 1.
    assert raw(0x1008268E, 10) == bytes.fromhex('01 9a 00 9b 00 2a 23 60 19 db')
    # Notification discrimination is zero/nonzero, not signed positive.
    assert raw(0x10082FAA, 4) == bytes.fromhex('3b 68 e3 b9')
    assert raw(0x100822DA, 8) == bytes.fromhex('62 68 3b 68 9a 42 03 d0')
    assert raw(0x10082FF6, 12) == bytes.fromhex('2a 68 3b 68 d5 f8 10 80 9a 42 09 d1')
