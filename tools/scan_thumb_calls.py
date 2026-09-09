"""Pinned BL candidates, with optional B.W and secondary-image coverage."""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def branch_target(address, first, second, *, include_tail=False):
    opcode = second & 0xD000
    if first & 0xF800 != 0xF000 or opcode not in (
            (0xD000, 0x9000) if include_tail else (0xD000,)):
        return None
    sign = (first >> 10) & 1
    i1 = 1 ^ ((second >> 13) & 1) ^ sign
    i2 = 1 ^ ((second >> 11) & 1) ^ sign
    offset = (sign << 24) | (i1 << 23) | (i2 << 22)
    offset |= (first & 0x3FF) << 12 | (second & 0x7FF) << 1
    if sign:
        offset -= 1 << 25
    return (address + 4 + offset) & 0xFFFFFFFF


def bl_target(address, first, second):
    return branch_target(address, first, second)


def scan(image, targets, *, include_tail=False, include_secondary=False):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    hits = []
    regions = [(e.destination, e.data_offset, e.length)
               for e in parse_primary_elements(image)]
    if include_secondary:
        split = struct.unpack_from('<I', image, 4)[0]
        base = struct.unpack_from('<I', image, 0x2C)[0]
        regions.append((base, split, len(image) - split))
    for base, position0, length in regions:
        for offset in range(0, length - 3, 2):
            address = base + offset
            position = position0 + offset
            first, second = struct.unpack_from('<HH', image, position)
            target = branch_target(address, first, second, include_tail=include_tail)
            if target in targets:
                hits.append(dict(address=address, target=target))
    return dict(candidates=hits, instruction_classification_required=True,
                scope=dict(primary=True, secondary=include_secondary,
                           bl=True, unconditional_bw=include_tail,
                           indirect=False, conditional_branches=False))


if __name__ == '__main__':
    import json
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('targets', nargs='+', type=lambda t: int(t, 16))
    parser.add_argument('--include-tail', action='store_true')
    parser.add_argument('--include-secondary', action='store_true')
    args = parser.parse_args()
    print(json.dumps(scan(args.image.read_bytes(), set(args.targets),
                          include_tail=args.include_tail,
                          include_secondary=args.include_secondary), indent=2))
