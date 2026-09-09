"""Find literal pointer candidates in pinned primary and secondary payloads."""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def scan(image, start, end):
    if not 0 <= start < end <= 0x100000000:
        raise ValueError('invalid half-open pointer range')
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    payloads = [(e.data_offset, e.data_end, e.destination)
                for e in parse_primary_elements(image)]
    split = struct.unpack_from('<I', image, 4)[0]
    payloads.append((split, len(image), struct.unpack_from('<I', image, 0x2C)[0]))
    hits = []
    for first, last, base in payloads:
        for offset in range(first, last - 3):
            value = struct.unpack_from('<I', image, offset)[0]
            if start <= value < end:
                hits.append(dict(site=base + offset - first, value=value))
    return hits


if __name__ == '__main__':
    import sys
    from pathlib import Path
    for hit in scan(Path(sys.argv[1]).read_bytes(), int(sys.argv[2], 16),
                    int(sys.argv[3], 16)):
        print(f"site={hit['site']:08x} value={hit['value']:08x}")
