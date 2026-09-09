"""In-memory fourth-element geometry experiment; not an installation tool."""
import hashlib
import struct

from analyze_ssp1_framing import STOCK_SHA
from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements, DESCRIPTOR_SIZE

START = 0x2000D480
END = 0x2000D800


def append_for_offline_test(stock: bytes, payload: bytes) -> bytes:
    """Preserve three stock load ranges and add one sparse experimental range.

    This exercises format geometry only. It neither proves that the TT loader
    accepts four elements nor authorizes ownership of the candidate SRAM gap.
    """
    if hashlib.sha256(stock).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    if not payload or len(payload) > END - START:
        raise ValueError('payload must fit the experimental USB gap')
    before = parse_primary_elements(stock)
    if [(e.destination, e.runtime_end) for e in before] != [
            (0x10008EE0, 0x10016B1C), (0x10080000, 0x10089930),
            (0x20001860, 0x200020A3)]:
        raise ValueError('unexpected stock load geometry')
    insertion = before[-1].next_offset
    delta = DESCRIPTOR_SIZE + len(payload)
    descriptor = struct.pack('<III', len(payload), START, insertion + delta)
    result = bytearray(stock[:insertion] + descriptor + payload + stock[insertion:])
    split = struct.unpack_from('<I', stock, 4)[0]
    struct.pack_into('<I', result, 4, split + delta)
    struct.pack_into('<I', result, 0x10, 4)
    result = refresh_checksums(bytes(result))
    after = parse_primary_elements(result)
    if after[:3] != before:
        raise AssertionError('original load descriptors changed')
    for element in before:
        if result[element.data_offset:element.data_end] != stock[element.data_offset:element.data_end]:
            raise AssertionError('original loaded bytes changed')
    if result[split + delta:] != stock[split:]:
        raise AssertionError('secondary object changed')
    if (after[-1].destination, after[-1].runtime_end) != (START, START + len(payload)):
        raise AssertionError('experimental destination mismatch')
    return result


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('payload', type=Path)
    args = parser.parse_args()
    stock, payload = args.stock.read_bytes(), args.payload.read_bytes()
    result = append_for_offline_test(stock, payload)
    print(json.dumps(dict(experiment='fourth-element decoded geometry only',
        placement_authorized=False, tt_loader_support_proven=False,
        installation_artifact_written=False, payload_bytes=len(payload),
        image_growth=len(result)-len(stock), sha256=hashlib.sha256(result).hexdigest()), indent=2))
