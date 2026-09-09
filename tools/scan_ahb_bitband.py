"""Offline literal scan of AHB bit-band aliases; never non-use proof."""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

TAIL_START = 0x200020A4
TAIL_END = 0x20004000
ALIAS_START = 0x22000000 + (TAIL_START - 0x20000000) * 32
ALIAS_END = 0x22000000 + (TAIL_END - 0x20000000) * 32


def alias_bounds(start, end):
    if not 0x20000000 <= start < end <= 0x20100000:
        raise ValueError('target must be within the SRAM bit-band window')
    return (0x22000000 + (start - 0x20000000)*32,
            0x22000000 + (end - 0x20000000)*32)


def scan_payload(payload, runtime, file_offset, start=TAIL_START, end=TAIL_END):
    alias_start, alias_end = alias_bounds(start, end)
    hits = []
    for offset in range(len(payload) - 3):
        value = struct.unpack_from('<I', payload, offset)[0]
        if alias_start <= value <= alias_end:
            relative = value - 0x22000000
            hits.append(dict(runtime=runtime+offset, file_offset=file_offset+offset,
                             value=value, byte_address=0x20000000+relative//32,
                             bit=(relative % 32)//4, word_aligned=value % 4 == 0,
                             one_past_end=value == alias_end))
    return hits


def analyze(image, start=TAIL_START, end=TAIL_END):
    alias_start, alias_end = alias_bounds(start, end)
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)
    hits = []
    for element in elements:
        hits.extend(scan_payload(image[element.data_offset:element.data_end],
                                 element.destination, element.data_offset, start, end))
    split = struct.unpack_from('<I', image, 4)[0]
    secondary = struct.unpack_from('<I', image, 0x2C)[0]
    hits.extend(scan_payload(image[split:], secondary, split, start, end))
    return dict(alias_start=alias_start, alias_end=alias_end,
                target_start=start, target_end=end,
                literal_candidates=hits, placement_authorized=False,
                caveat='Literal candidates only; computed aliases and undecoded access paths remain.')


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--start', type=lambda s: int(s, 0), default=TAIL_START)
    parser.add_argument('--end', type=lambda s: int(s, 0), default=TAIL_END)
    args = parser.parse_args()
    print(json.dumps(analyze(args.image.read_bytes(), args.start, args.end), indent=2))
