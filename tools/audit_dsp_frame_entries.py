"""Pinned direct-branch/literal inventory; not complete indirect-call coverage."""
import hashlib
import struct
from scan_thumb_calls import scan
from amplifi_loader_elements import parse_primary_elements

TARGETS={0x10082488:'write_leaf',0x1008249a:'header',0x100824cc:'fixed',
         0x100824fa:'streamed',0x1008257a:'notification'}


def audit(image):
    branches=scan(image,set(TARGETS),include_tail=True,include_secondary=True)
    regions=[(e.destination,e.data_offset,e.length) for e in parse_primary_elements(image)]
    split=struct.unpack_from('<I',image,4)[0]
    regions.append((struct.unpack_from('<I',image,44)[0],split,len(image)-split))
    literals=[]
    for base,offset,length in regions:
        data=image[offset:offset+length]
        for target in TARGETS:
            for value in (target,target|1):
                needle=struct.pack('<I',value)
                start=0
                while (position:=data.find(needle,start))!=-1:
                    literals.append(dict(address=base+position,value=value,target=target))
                    start=position+1
    return dict(image_sha256=hashlib.sha256(image).hexdigest(),
                direct_candidates=branches['candidates'],literal_candidates=literals,
                scope=branches['scope'],instruction_classification_required=True,
                complete_producer_coverage=False,
                caveat='No exact entry literals does not exclude computed pointers, interior entries or other stream writers.')


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    result=audit(args.image.read_bytes())
    with args.output.open('x') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
    print(f'direct candidates={len(result["direct_candidates"])} literal candidates={len(result["literal_candidates"])} complete_producer_coverage=false')
