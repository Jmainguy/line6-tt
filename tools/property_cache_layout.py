"""Pinned stock initial cache-pool geometry; not a live RAM read policy."""
import hashlib
import json
from pathlib import Path
import struct

from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def analyze(image):
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError("expected pinned stock image 0")
    elements = parse_primary_elements(image)
    literal = 0x10082af4
    element = next(e for e in elements if e.destination <= literal and literal + 4 <= e.runtime_end)
    context = struct.unpack_from("<I", image, element.file_offset_for_runtime(literal))[0]
    def literal_word(address):
        e = next(e for e in elements if e.destination <= address and address + 4 <= e.runtime_end)
        return struct.unpack_from("<I", image, e.file_offset_for_runtime(address))[0]
    pools = []
    # Arguments verified in property-cache-pool-setup-instructions.txt.
    for name, control, storage, size, stride in (
            ("callbacks", 0x228, 0x200, 0x28, 0x14),
            ("pending", 0x3d4, 0x254, 0x180, 0x18),
            ("objects", 0x660, 0x400, 0x260, 0x20),
            ("listeners", 0x884, 0x684, 0x200, 0x10)):
        # 0x10014454 uses storage+8 and (storage_size-8)/stride.
        count = (size - 8) // stride
        start = context + storage + 8
        pools.append(dict(name=name, control=context + control, storage=context + storage,
                          storage_size=size, stride=stride, initial_count=count,
                          first_record=start, records_end_exclusive=start + count * stride,
                          record_addresses=list(range(start, start + count * stride, stride))))
    return dict(source_sha256=STOCK_SHA, context_literal=literal, context=context,
                root_pointer_address=context + 0x250, pools=pools,
                static_subscription=dict(record=literal_word(0x1008865c),
                                         descriptor=literal_word(0x10088644),
                                         callback_thumb=literal_word(0x10088660),
                                         listener_pointer_storage=literal_word(0x10088664),
                                         property_identity="unresolved", freshness="unproven"),
                scope="Initial pool slots only; allocation status, growth, external property pointers and live consistency unproven.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = analyze((root / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes())
    output = root / "evidence/derived/firmware/phase6/property-cache-initial-layout.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
