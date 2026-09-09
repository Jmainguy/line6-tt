"""Pin stock clock instruction evidence; not proof of live interrupt cadence."""
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_stock_clock_getter_and_update():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)
    for address, hex_bytes in (
        (0x10008f3c, 'f5680110'),      # vector 15 at installed table+0x3c
        (0x10009044, '124813490160'),  # install vector table
        (0x10009090, '08ed00e0008f0010'),
        (0x10009062, '4ff0b402'),      # setup constant, not milliseconds
        (0x100090f0, '13460a460146114800f0e6f9'),
        (0x100094f8, 'c2e90001'),      # startup clears the counter pair
        (0x100168f0, 'cdcccccc'),      # wait conversion multiplier
        (0x10009438, '014b18687047'),  # leaf getter
        (0x10009440, '08000010'),      # low counter word
        (0x10009594, '08000010'),      # initialization pair base
        (0x100095b4, '4143034b062201391a6059607047'),
        (0x100095c4, '10e000e0'),      # SysTick setup base
        (0x10016914, '01200021'),      # add one, high carry
        (0x1001691a, 'dce900231218'),
        (0x10016924, '43eb0103'),
        (0x10016930, 'cce90023'),      # store counter pair
        (0x10016990, '08000010'),
        (0x10016984, '041000e0'),      # distinct sampled cycle source
        (0x1001698c, '68000010'),      # distinct cycle accumulator
    ):
        expected = bytes.fromhex(hex_bytes)
        element = next(e for e in elements if e.destination <= address
                       and address + len(expected) <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        assert image[offset:offset + len(expected)] == expected, hex(address)
