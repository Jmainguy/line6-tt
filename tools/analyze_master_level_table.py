"""Recover pinned stock Master level table; no hardware or DSP transactions."""
import hashlib
import json
from pathlib import Path
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def analyze(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)
    literal = 0x10086160
    element = next(e for e in elements if e.destination <= literal
                   and literal + 4 <= e.runtime_end)
    address = struct.unpack_from('<I', image, element.file_offset_for_runtime(literal))[0]
    split = struct.unpack_from('<I', image, 4)[0]
    secondary_base = struct.unpack_from('<I', image, 0x2c)[0]
    offset = split + address - secondary_base
    if address != 0x140101e8 or not split <= offset <= len(image) - 100:
        raise ValueError('unexpected Master table placement')
    words = struct.unpack_from('<25I', image, offset)
    levels = struct.unpack_from('<25f', image, offset)
    return dict(source_sha256=STOCK_SHA, literal_address=hex(literal),
                table_address=hex(address), file_offset=offset,
                service_index=0, catalog_key=0x260,
                levels=[dict(index=i, raw_word=f'{word:08x}', value=value)
                        for i, (word, value) in enumerate(zip(words, levels))],
                scope='Stock Master lookup values, not measured gain, connector coverage, or live write authorization.')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()), indent=2))
