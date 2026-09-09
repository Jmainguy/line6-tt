"""Reviewed pinned-stock kick stack, excluding exceptions/caller frames.

1000a1e8 pops its 16-byte frame before tail-branching to 1000a1ba;
that frameless routine tail-branches to queue 10084524 (16 bytes).
Queue calls frameless list insertion and signal 100165ce (16 bytes).
Signal calls only frameless mask/head/PendSV helpers. Thus max(16,16+16)=32.
Byte/callsite coverage is in test_reader_stock_kick_stack.py.
"""
import hashlib
from pathlib import Path
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target
import struct


def verified_stock_kick_stack(root):
    image=(Path(root)/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    if hashlib.sha256(image).hexdigest()!=STOCK_SHA:
        raise ValueError('stock image hash mismatch')
    elements=parse_primary_elements(image)
    def raw(address,size):
        element=next(e for e in elements if e.destination<=address and address+size<=e.runtime_end)
        offset=element.file_offset_for_runtime(address)
        return image[offset:offset+size]
    pins={
        0x1000a1e8:'70b5', 0x1000a220:'bde87040',0x1000a228:'70bd',
        0x10084524:'70b5',0x10084550:'70bd',0x10084556:'70bd',
        0x100165ce:'70b5',0x10016622:'70bd',
        0x10014524:'c2690369d01a7047',
        0x100143ca:'436808604b6019600b6859607047',
        0x1001640e:'eff3108072b600f0010080f001007047',
        0x1001641e:'00b162b67047',
        0x10016828:'014b18687047',
        0x10009274:'034b4ff080521a60bff36f8f7047',
    }
    for address,hex_bytes in pins.items():
        expected=bytes.fromhex(hex_bytes)
        if raw(address,len(expected))!=expected:
            raise ValueError(f'stock frame/helper mismatch at {address:x}')
    edges={0x1000a1f0:0x10014524,0x1000a224:0x1000a1ba,
           0x1000a1e2:0x10084524,0x1008452c:0x1008449e,
           0x1008453c:0x100143f2,0x10084544:0x1008446e,
           0x1008454a:0x100844a2,0x1008449e:0x1001640e,
           0x100143f2:0x100143ca,0x1008446e:0x100165ce,
           0x100844a2:0x1001641e,0x100165d2:0x1001640e,
           0x100165d8:0x10016828,0x100165f4:0x1001641e,
           0x100165f8:0x10009274,0x1001661c:0x1001641e}
    for address,target in edges.items():
        if branch_target(address,*struct.unpack('<HH',raw(address,4)),include_tail=True)!=target:
            raise ValueError(f'stock edge mismatch at {address:x}')
    return 32


def verified_stock_signal_stack(root):
    """Signal's 16-byte subtree, reusing the pinned kick/signal proof above.

    This is a frame cost only: linked-list integrity, scheduling latency and
    exception overhead are separate. Reverify the stock identity and helper
    edges rather than deriving this from a symbol's name alone.
    """
    verified_stock_kick_stack(root)
    return 16
