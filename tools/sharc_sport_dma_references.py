"""Pin real I-register SPORT DMA references in official SHARC image 4."""
import hashlib
from pathlib import Path

from analyze_firmware_corpus import SHARC_TAGS,sharc_boot_stream
from sharc_transport_markers import IMAGE_SHA256,decode_selected,unpack_l48

BASES={0xc40:'SPORT0A',0xc44:'SPORT0B',0xc48:'SPORT1A',0xc4c:'SPORT1B',
       0x440:'SPORT2A',0x448:'SPORT3A',0x840:'SPORT4A',0x844:'SPORT4B'}
LOADS=(0x8cdca,0x8cdcc,0x8cde6,0x8cde9,0x8cdec,0x8cdef,0x8cdf2,0x8cdf5)


def _words(data):
    result={}
    for stream in sharc_boot_stream(data)['streams']:
        for block in stream['blocks']:
            if SHARC_TAGS[block['tag']][1]!=6:continue
            start=block['header_offset']+12
            words=unpack_l48(data[start:start+block['stored_payload_bytes']],block['word_count'])
            result.update({block['target']+i:w for i,w in enumerate(words)})
    return result


def analyze(data):
    if hashlib.sha256(data).hexdigest()!=IMAGE_SHA256:
        raise ValueError('expected pinned image 4')
    words=_words(data);loads=[]
    for at in LOADS:
        d=decode_selected(words[at],at);address=d.get('immediate')
        if (d.get('kind'),d.get('ureg_name'))!=('type17a','I4') or address not in BASES:
            raise ValueError('SPORT DMA base load changed')
        loads.append(dict(instruction=d,register_base=address,channel=BASES[address]))
    common=decode_selected(words[0x8cdce],0x8cdce)
    if (common.get('kind'),common.get('memory'),common.get('direction'),
        common.get('index'),common.get('modify'),common.get('ureg_code'))!=(
            'type3a','DM','read',4,5,1):
        raise ValueError('common SPORT parameter read changed')
    branches=[]
    for at in (0x8cde8,0x8cdeb,0x8cdee,0x8cdf1,0x8cdf4):
        d=decode_selected(words[at],at)
        if d.get('target')!=0x8cdcd or not d.get('delayed'):
            raise ValueError('SPORT dispatch branch changed')
        branches.append(d)
    return dict(image_sha256=IMAGE_SHA256,base_loads=loads,common_parameter_read=common,
        direct_delayed_branches=branches,
        interpretation='I4 is a genuine address register; DM(I4,M5) reads a runtime-selected parameter within a selected SPORT DMA group',
        caveats=['M5 value and selected parameter are unresolved','0x8cdca is an indirect-jump delay-slot lead',
            'DMA parameter access does not establish SPORT control, DAI pin routing, converter identity, or active channel'])


if __name__=='__main__':
    import json
    root=Path(__file__).resolve().parents[1]
    print(json.dumps(analyze((root/'evidence/derived/l6ia/image-04-decoded.bin').read_bytes()),indent=2))
