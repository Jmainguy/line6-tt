#!/usr/bin/env python3
"""Generate fixed reader-hook originals from the hash-pinned stock image."""
from __future__ import annotations
import hashlib
from pathlib import Path
import sys
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

ROOT=Path(__file__).resolve().parents[1]
SITES=(
    ("ID",0x10082288,10),("FIXED",0x100824cc,4),
    ("STREAMED",0x100824fa,4),("NOTIFICATION",0x1008257a,4),
    ("REPLY",0x10082fe8,4),("CLOSE",0x100829d6,4),
    ("MODEL",0x10082bd4,4),
)
def main(output:Path)->None:
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    if hashlib.sha256(image).hexdigest()!=STOCK_SHA: raise ValueError('stock SHA mismatch')
    elements=parse_primary_elements(image)
    lines=['/* Generated from pinned stock image; do not edit. */','#ifndef TT_PHASE8_READER_STOCK_MANIFEST_H','#define TT_PHASE8_READER_STOCK_MANIFEST_H']
    for name,address,length in SITES:
        element=next(e for e in elements if e.destination<=address and address+length<=e.runtime_end)
        raw=image[element.file_offset_for_runtime(address):element.file_offset_for_runtime(address)+length]
        values=', '.join(f'0x{x:02x}' for x in raw)
        lines += [f'#define TT_READER_{name}_ADDRESS 0x{address:08x}u',
                  f'#define TT_READER_{name}_LENGTH {length}u',
                  f'#define TT_READER_{name}_ORIGINAL {{{values}}}']
    lines += ['#endif','']
    output.write_text('\n'.join(lines))
if __name__=='__main__': main(Path(sys.argv[1]))
