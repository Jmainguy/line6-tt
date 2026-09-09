"""Pinned LPC1820 placement leads; literal hits do not prove runtime ownership."""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

# NXP UM10430 table 5: LPC1820 has no bank at 0x20008000.
REGIONS = (
    ('local_second_tail', 0x10089930, 0x1008A000),
    ('ahb_first_tail_aligned', 0x200020A4, 0x20004000),
    ('ahb_usb_etb_bank', 0x2000C000, 0x20010000),
)

def analyze(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    elements = parse_primary_elements(image)
    if [(e.destination, e.runtime_end) for e in elements] != [
            (0x10008EE0, 0x10016B1C), (0x10080000, 0x10089930),
            (0x20001860, 0x200020A3)]:
        raise ValueError('unexpected primary geometry')
    split = struct.unpack_from('<I', image, 4)[0]
    payloads = [(e.data_offset, e.data_end, e.destination) for e in elements]
    payloads.append((split, len(image), struct.unpack_from('<I', image, 0x2C)[0]))
    results = [dict(name=n, start=a, end=b, bytes=b-a, literal_candidates=[])
               for n, a, b in REGIONS]
    for first, last, runtime in payloads:
        for offset in range(first, last - 3):
            value = struct.unpack_from('<I', image, offset)[0]
            for result in results:
                if result['start'] <= value <= result['end']:
                    result['literal_candidates'].append(dict(
                        file_offset=offset, runtime=runtime + offset-first,
                        value=value, one_past_end=value == result['end']))
    return dict(regions=results, placement_authorized=False,
                caveat='All byte alignments; includes one-past-end constants. '
                       'Misses computed addresses, aliases, DMA and dynamic owners. '
                       'USB/ETB bank is known used, not a free-space claim.')

if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = json.dumps(analyze(args.image.read_bytes()), indent=2) + '\n'
    if args.output:
        with args.output.open('x') as out:
            out.write(report)
    else:
        print(report, end='')
