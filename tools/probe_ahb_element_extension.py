"""In-memory stock element extension experiment; no installable output or USB."""
import hashlib
import struct

from amplifi_firmware import refresh_checksums, validate_image
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

START = 0x200020A4
END = 0x20004000
BRIDGE_V5_SHA = 'cfcf29df4dfe6acf7fccc8a1858d86e51b0d5f0fe49e8ee1553faa839ed16b0d'
AHB_WORD_SHA = '4dea73f72484daa60f866cb672e6bef61e2b104105b2f4106ea1f4145ee10abf'


def extend_for_offline_test(stock: bytes, payload: bytes) -> bytes:
    """Exercise decoded-object geometry only, never authorize placement."""
    if hashlib.sha256(stock).hexdigest() not in (STOCK_SHA, BRIDGE_V5_SHA, AHB_WORD_SHA):
        raise ValueError('expected pinned stock or accepted diagnostic image 0')
    if not payload or len(payload) > END - START:
        raise ValueError('payload must fit candidate AHB tail')
    elements = parse_primary_elements(stock)
    if len(elements) != 3:
        raise ValueError('expected three primary elements')
    last = elements[-1]
    if (last.destination, last.runtime_end) != (0x20001860, START - 1):
        raise ValueError('unexpected third element geometry')
    addition = bytes(START - last.runtime_end) + payload
    delta = len(addition)
    insertion = last.data_end
    result = bytearray(stock[:insertion] + addition + stock[insertion:])
    struct.pack_into('<I', result, last.descriptor_offset, last.length + delta)
    struct.pack_into('<I', result, last.descriptor_offset + 8, last.next_offset + delta)
    split = struct.unpack_from('<I', stock, 4)[0]
    struct.pack_into('<I', result, 4, split + delta)
    result = refresh_checksums(bytes(result))
    validate_image(result)
    rebuilt = parse_primary_elements(result)
    if rebuilt[-1].runtime_end != START + len(payload):
        raise AssertionError('extension runtime mismatch')
    for before, after in zip(elements, rebuilt, strict=True):
        if result[after.data_offset:after.data_offset + before.length] != stock[before.data_offset:before.data_end]:
            raise AssertionError('stock primary payload changed')
    if result[split + delta:] != stock[split:]:
        raise AssertionError('secondary payload changed')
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
    result = extend_for_offline_test(stock, payload)
    print(json.dumps(dict(experiment='decoded-object geometry only',
                          placement_authorized=False, installation_artifact_written=False,
                          payload_bytes=len(payload), image_growth=len(result)-len(stock),
                          result_sha256=hashlib.sha256(result).hexdigest()), indent=2))
