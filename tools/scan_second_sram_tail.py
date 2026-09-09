"""Offline literal candidates into the second SRAM tail; never proof of non-use."""
import hashlib
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def scan(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)
    start, end = elements[1].runtime_end, 0x1008A000
    if elements[1].destination != 0x10080000 or start != 0x10089930:
        raise ValueError('unexpected second SRAM load geometry')
    split = struct.unpack_from('<I', image, 4)[0]
    regions = [(e.data_offset, e.data_end, e.destination) for e in elements]
    regions.append((split, len(image), struct.unpack_from('<I', image, 0x2C)[0]))
    hits = []
    for first, last, runtime in regions:
        # Every byte alignment, never crossing payload/descriptor boundaries.
        for offset in range(first, last - 3):
            value = struct.unpack_from('<I', image, offset)[0]
            if start <= value <= end:  # Include one-past-end constants.
                hits.append(dict(file_offset=offset, runtime=runtime + offset - first,
                                 value=value))
    return dict(start=start, end=end, bytes=end-start, literal_candidates=hits,
                placement_authorized=False,
                caveat='Does not detect computed addresses, aliases, or dynamic ownership.')


if __name__ == '__main__':
    import json
    import sys
    from pathlib import Path
    print(json.dumps(scan(Path(sys.argv[1]).read_bytes()), indent=2))
