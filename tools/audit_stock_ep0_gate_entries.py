"""Pinned raw branch/pointer audit for entry around stock EP0 gates.

Candidates are not a disassembled control-flow graph. Computed register calls,
constructed addresses and code outside these image payloads remain unproved.
"""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target
from scan_image_pointer_range import scan as pointer_scan

RANGES=((0x10011f58,0x10011fac),(0x10011fd8,0x10012024))


def signed(value,bits):
    return value-(1<<bits) if value&(1<<(bits-1)) else value


def move_wide(first,second):
    opcode=first&0xfbf0
    if opcode not in (0xf240,0xf2c0) or second&0x8000:
        return None
    register=(second>>8)&15
    if register==15:return None
    immediate=((first&15)<<12)|(((first>>10)&1)<<11)
    immediate|=(((second>>12)&7)<<8)|(second&255)
    return {'kind':'movt' if opcode==0xf2c0 else 'movw',
            'register':register,'immediate':immediate}


def other_branch(address,first,second):
    if first&0xf800==0xe000:  # 16-bit unconditional B
        return (address+4+signed((first&0x7ff)<<1,12))&0xffffffff
    if first&0xf000==0xd000 and (first>>8)&15<14:
        return (address+4+signed((first&255)<<1,9))&0xffffffff
    if first&0xf500==0xb100:  # CBZ/CBNZ, forward only
        return address+4+((first>>9)&1)*64+((first>>3)&31)*2
    if (first&0xf800==0xf000 and second&0xd000==0x8000
            and (first>>6)&15<14):  # conditional B.W, non-inverted J bits
        immediate=(((first>>10)&1)<<20)|(((second>>11)&1)<<19)
        immediate|=(((second>>13)&1)<<18)|((first&63)<<12)|((second&0x7ff)<<1)
        return (address+4+signed(immediate,21))&0xffffffff
    return None


def audit(image):
    if hashlib.sha256(image).hexdigest()!=STOCK_SHA:
        raise ValueError('expected pinned stock image 0')
    regions=[(e.destination,e.data_offset,e.length) for e in parse_primary_elements(image)]
    split=struct.unpack_from('<I',image,4)[0]
    regions.append((struct.unpack_from('<I',image,0x2c)[0],split,len(image)-split))
    external=[]
    internal=[]
    wide_moves=[]
    for base,offset,length in regions:
        for delta in range(0,length-1,2):
            address=base+delta
            first=struct.unpack_from('<H',image,offset+delta)[0]
            second=struct.unpack_from('<H',image,offset+delta+2)[0] if delta+4<=length else 0
            move=move_wide(first,second) if delta+4<=length else None
            if move:wide_moves.append({'address':address,**move})
            target=branch_target(address,first,second,include_tail=True)
            if target is None:target=other_branch(address,first,second)
            for start,end in RANGES:
                if target is not None and start<=target<end:
                    hit={'address':address,'target':target,'entry':target==start}
                    (internal if start<=address<end else external).append(hit)
    pointers=[hit for start,end in RANGES for hit in pointer_scan(image,start,end)]
    return {'image_sha256':STOCK_SHA,'external_branch_candidates':external,
        'internal_branch_candidates':internal,'literal_pointer_candidates':pointers,
        'wide_move_candidates':wide_moves,
        'complete_producer_exclusion':False,
        'limitations':['raw halfword scan requires instruction classification',
            'register/computed transfers and constructed pointers not resolved',
            'only pinned primary and secondary image payloads scanned',
            'other DMA/controller writers and runtime hooks not covered']}


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    print(json.dumps(audit(parser.parse_args().image.read_bytes()),indent=2))
