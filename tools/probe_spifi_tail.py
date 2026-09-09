"""In-memory MainCode secondary extension experiment; no installable file output."""
import hashlib
import struct

from analyze_ssp1_framing import STOCK_SHA
from analyze_spifi_footprint import analyze
from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements

START, END = 0x1402D100, 0x14030000


def extend_for_offline_test(stock, payload):
    if hashlib.sha256(stock).hexdigest() != STOCK_SHA:
        raise ValueError('expected pinned TT MainCode image 0')
    if not payload or len(payload) > END - START:
        raise ValueError('payload must fit existing MainCode erase footprint')
    before = analyze(stock)
    if before['sector_erases'] != [0x10000, 0x30000]:
        raise ValueError('unexpected erase footprint')
    split = struct.unpack_from('<I', stock, 4)[0]
    payload_offset = split + START - before['runtime']
    result = bytearray(stock + b'\xff' * (payload_offset - len(stock)) + payload)
    # Explicitly declare/pad the final page; never rely on stale stack bytes.
    result.extend(b'\xff' * (-(len(result)-split) % 256))
    struct.pack_into('<I', result, 0x28, len(result)-split)
    result = refresh_checksums(bytes(result))
    after = analyze(result)
    if after['sector_erases'] != before['sector_erases']:
        raise AssertionError('extension enlarged erase footprint')
    if parse_primary_elements(result) != parse_primary_elements(stock):
        raise AssertionError('primary load descriptors changed')
    allowed = set(range(0x24, 0x2C))
    if any(a != b for i, (a, b) in enumerate(zip(stock, result)) if i not in allowed):
        raise AssertionError('original bytes changed outside length/CRC fields')
    return result


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('payload', type=Path)
    args = parser.parse_args()
    payload = args.payload.read_bytes()
    result = extend_for_offline_test(args.stock.read_bytes(), payload)
    print(json.dumps(dict(experiment='same-sector secondary extension',
        payload_runtime=START, payload_bytes=len(payload), capacity_bytes=END-START,
        footprint=analyze(result), installation_artifact_written=False,
        installed=False, execution_proven=False), indent=2))
