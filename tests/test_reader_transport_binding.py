"""Pin readiness/binding instructions, not a connection-epoch proof."""
import hashlib
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_stock_binding_and_ready_predicate():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)
    for address, raw in (
        (0x10082bd4, '2de9ff41046807460e46002c'), # prologue/context read; later CMP overwrites hook flags
        (0x100829be, '5960'),         # proxy+4 = embedded stream
        (0x100829d6, '0023436018467047'),  # clear binding on close
        (0x1000a34a, 'd4f8bc01fff7baff68b3'), # state +1bc -> predicate -> reject
        (0x1000a2c6, 'a0f10303584240eb03007047'), # state ==3
        (0x1000a354, '04f1500a'),     # TX metadata stream+50
    ):
        expected = bytes.fromhex(raw)
        e = next(e for e in elements if e.destination <= address and
                 address + len(expected) <= e.runtime_end)
        start = e.file_offset_for_runtime(address)
        assert image[start:start+len(expected)] == expected
