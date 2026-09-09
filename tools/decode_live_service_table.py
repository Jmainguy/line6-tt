"""Decode the fixed 16-record service table; never follow its pointers."""
import hashlib
import re
import struct
from phase3_protocol import decode_response
from firmware_catalog_symbols import extract
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA

BASE=0x100162c4
SIZE=320


def from_transcript(text):
    lines=text.splitlines()
    if len(lines)!=7:
        raise ValueError('expected exactly seven fixed-table monitor responses')
    bodies=[]
    for i,line in enumerate(lines):
        match=re.fullmatch(r'direction=in request=0x69 command=5 sequence=(\d+) bytes=64 raw=([0-9a-f]{128})',line)
        if not match or int(match[1])!=1130+i:
            raise ValueError('unexpected fixed-table transcript sequence or format')
        response=decode_response(bytes.fromhex(match[2]))
        if (response.command,response.status,response.flags,response.sequence,len(response.body))!=(5,0,0,1130+i,48):
            raise ValueError('invalid fixed-table response')
        bodies.append(response.body)
    return b''.join(bodies)[4:4+SIZE]


def decode(data,stock,image5):
    if len(data)!=SIZE or hashlib.sha256(stock).hexdigest()!=STOCK_SHA:
        raise ValueError('expected exact table and pinned stock image')
    first=parse_primary_elements(stock)[0]
    offset=first.file_offset_for_runtime(BASE)
    original=stock[offset:offset+SIZE]
    _,symbols=extract(image5)
    names={s.symbol_id:s.name for s in symbols.symbols}
    records=[]
    for i in range(16):
        key,obj,desc,capacity,count=struct.unpack_from('<5I',data,20*i)
        old=struct.unpack_from('<5I',original,20*i)
        if (key,desc,capacity)!=(old[0],old[2],old[3]) or count>capacity:
            raise ValueError(f'record {i} differs from fixed metadata or exceeds capacity')
        records.append(dict(index=i,catalog_key=key,name=names.get(key),
                            lpc_object_pointer=obj,descriptor_pointer=desc,
                            descriptor_capacity=capacity,descriptor_count=count,
                            object_pointer_observed_nonzero=obj!=0,
                            peer_handle=None,live_binding_authorized=False))
    return dict(base=BASE,bytes=SIZE,sha256=hashlib.sha256(data).hexdigest(),
                records=records,atomic=False,pointers_followed=False,
                submission_authorized=False)


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('transcript',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    result=decode(from_transcript(args.transcript.read_text()),
                  (root/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes(),
                  (root/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    with args.output.open('x') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
    for record in result['records']:
        print(record)
