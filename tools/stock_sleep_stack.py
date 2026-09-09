"""Pinned stock timed-sleep stack: 16 bytes, excluding caller/exception frames.

All four called helpers are frameless. Sleep pops its own frame before the
tail branch to PendSV request. Current-task pointer arithmetic is unchecked:
this proves stack cost, not valid task identity or bounded scheduling latency.
"""
import hashlib
import struct
from pathlib import Path
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target


def verified_stock_sleep_stack(root):
    image = (Path(root)/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError('stock image hash mismatch')
    elements = parse_primary_elements(image)
    def raw(address, size):
        element = next(e for e in elements if e.destination <= address
                       and address+size <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        return image[offset:offset+size]
    pins = {
        0x100168ac: '104b70b500f10905a3fb0525ed0808bf0125',
        0x100168c2: '0646',
        0x100168c8: '6ff0010383600446',
        0x100168d4: '2369451923f00203304625622361',
        0x100168e6: 'bde87040',
        0x1001640e: 'eff3108072b600f0010080f001007047',
        0x1001641e: '00b162b67047',
        0x10016834: '034b2c201a68034b00fb02307047',
        0x10016844: '4477001048770010',
        0x10009438: '014b18687047',
        0x10009440: '08000010',
        0x1000929c: '034b4ff080521a60bff36f8f7047',
        0x100092ac: '04ed00e0',
    }
    for address, encoded in pins.items():
        expected = bytes.fromhex(encoded)
        if raw(address, len(expected)) != expected:
            raise ValueError(f'stock sleep/helper mismatch at {address:x}')
    for address, target in {0x100168be: 0x1001640e, 0x100168c4: 0x10016834,
                            0x100168d0: 0x10009438, 0x100168e2: 0x1001641e,
                            0x100168ea: 0x1000929c}.items():
        if branch_target(address, *struct.unpack('<HH', raw(address, 4)),
                         include_tail=True) != target:
            raise ValueError(f'stock sleep edge mismatch at {address:x}')
    return 16
