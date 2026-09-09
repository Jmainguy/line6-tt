"""Decode bounded S/PDIF/SRC direct references in pinned SHARC image 4."""
import hashlib
from pathlib import Path
from analyze_firmware_corpus import SHARC_TAGS,sharc_boot_stream
from sharc_transport_markers import IMAGE_SHA256,decode_selected,unpack_l48

NAMES={0x2490:'SRCCTL0',0x2491:'SRCCTL1',0x2492:'SRCMUTE',0x2498:'SRCRAT0',
  0x2499:'SRCRAT1',0x24a0:'DITCTL',0x24a1:'DITCHANA0',0x24a2:'DITCHANB0',
  0x24a8:'DIRCTL',0x24a9:'DIRSTAT',0x24aa:'DIRCHANL',0x24ab:'DIRCHANR',
  0x24c0:'PCG_CTLA0',0x24c1:'PCG_CTLA1',0x24c2:'PCG_CTLB0',0x24c3:'PCG_CTLB1',
  0x24c4:'PCG_PW1',0x24c5:'PCG_SYNC1',0x24c6:'PCG_CTLC0',0x24c7:'PCG_CTLC1',
  0x24c8:'PCG_CTLD0',0x24c9:'PCG_CTLD1',0x24ca:'PCG_PW2',0x24cb:'PCG_SYNC2',
  0x24d4:'DITCHANA1',0x24d5:'DITCHANA2',0x24d6:'DITCHANA3',0x24d7:'DITCHANA4',
  0x24d8:'DITCHANA5',0x24da:'DITCHANB1',0x24db:'DITCHANB2',0x24dc:'DITCHANB3',
  0x24dd:'DITCHANB4',0x24de:'DITCHANB5',0x24e0:'DITUSRBITA0',
  0x24e1:'DITUSRBITA1',0x24e2:'DITUSRBITA2',0x24e3:'DITUSRBITA3',
  0x24e4:'DITUSRBITA4',0x24e5:'DITUSRBITA5',0x24e8:'DITUSRBITB0',
  0x24e9:'DITUSRBITB1',0x24ea:'DITUSRBITB2',0x24eb:'DITUSRBITB3',
  0x24ec:'DITUSRBITB4',0x24ed:'DITUSRBITB5',0x24ef:'DITUSRUPD'}

def _decoded(data):
    for stream in sharc_boot_stream(data)['streams']:
        for block in stream['blocks']:
            if SHARC_TAGS[block['tag']][1]!=6:continue
            start=block['header_offset']+12
            words=unpack_l48(data[start:start+block['stored_payload_bytes']],block['word_count'])
            for i,word in enumerate(words):yield decode_selected(word,block['target']+i)

def analyze(data):
    if hashlib.sha256(data).hexdigest()!=IMAGE_SHA256:raise ValueError('expected pinned image 4')
    decoded=list(_decoded(data))
    direct=[dict(instruction=d,register_name=NAMES.get(d['direct_address'],'reserved-or-unmapped'))
      for d in decoded if d.get('kind')=='type10a_direct_move' and 0x2490<=d['direct_address']<=0x24ef]
    by_address={d['address']:d for d in decoded}
    banks=[]
    for at,address,name in ((0x8cb97,0x24e0,'DITUSRBITA0'),(0x8cbac,0x24e8,'DITUSRBITB0')):
        base=by_address[at]
        if (base.get('ureg_name'),base.get('immediate'))!=('B4',address):
            raise ValueError('S/PDIF user bank base changed')
        banks.append(dict(instruction=base,register_name=name))
    update=by_address[0x8cbb6];value=by_address[0x8cbb5]
    if (value.get('ureg_name'),value.get('immediate'))!=('R0',1) or not (
       update.get('kind')=='type10a_direct_move' and update.get('memory')=='DM' and
       update.get('direction')=='write' and update.get('ureg_name')=='R0' and
       update.get('direct_address')==0x24ef):
        raise ValueError('DIT user update sequence changed')
    return dict(image_sha256=IMAGE_SHA256,user_bit_banks=banks,
      user_update_value=value,user_update_write=update,direct_spdif_src_accesses=direct,
      caveats=['bank iteration value flow not fully decoded','no DAI pin assignment or live state',
        'S/PDIF metadata ownership does not prove audio-data source or separate optical bus'])

if __name__=='__main__':
    import json
    root=Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes()),indent=2))
