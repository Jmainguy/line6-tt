"""Join fixed SRAM copies offline; no device access or live binding authority."""
import hashlib
import struct
from decode_live_service_table import decode as decode_table, from_transcript
from firmware_catalog_symbols import extract


def decode(before,after,snapshot,stock,catalog):
    if before!=after:
        raise ValueError('service table changed across acquisition')
    if len(snapshot)!=2404:
        raise ValueError('expected exactly 2404 service SRAM bytes')
    table=decode_table(before,stock,catalog)
    _,symbols=extract(catalog)
    names={s.symbol_id:s.name for s in symbols.symbols}
    records=[]
    for record in table['records']:
        item=dict(record)
        pointer=record['lpc_object_pointer']
        offset=pointer-0x10004368
        item['object_snapshot_available']=0<=offset<=480 and offset%32==0
        if item['object_snapshot_available']:
            words=struct.unpack_from('<8I',snapshot,offset)
            item['object_raw_words']=list(words)
            item['observed_peer_handle_word']=words[1]
            item['observed_model_identity_word']=words[4]
        properties=[]
        count=record['descriptor_count']
        desc_offset=record['descriptor_pointer']-0x10006940
        if count and not (desc_offset>=0 and desc_offset%4==0 and desc_offset+count*20<=1892):
            raise ValueError('descriptor span outside fixed snapshot')
        for i in range(count):
            start=512+desc_offset+i*20
            key,tag_word,wire_id,extra1,extra2=struct.unpack_from('<5I',snapshot,start)
            tag=tag_word&255
            properties.append(dict(catalog_key=key,name=names.get(key),tag=tag,
                tag_padding_hex=snapshot[start+5:start+8].hex(),wire_property_id=wire_id,
                extra_raw_words=[extra1,extra2],scalar_tag_candidate=tag in (1,2,3,5,7),
                live_binding_authorized=False))
        item['properties']=properties
        records.append(item)
    return dict(table_sha256=table['sha256'],snapshot_sha256=hashlib.sha256(snapshot).hexdigest(),
        records=records,table_before_after_equal=True,atomic=False,
        object_lifetimes_verified=False,submission_authorized=False,
        caveat='Matching table copies do not exclude slot reuse or ABA changes; observed handle words are not approved bindings.')


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','snapshot','output'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    result=decode(from_transcript(args.before.read_text()),from_transcript(args.after.read_text()),
                  args.snapshot.read_bytes(),(root/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes(),
                  (root/'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
    with args.output.open('x') as stream:
        json.dump(result,stream,indent=2)
        stream.write('\n')
