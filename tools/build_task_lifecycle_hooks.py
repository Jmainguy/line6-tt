"""Offline task hook records only; not a complete/installable firmware image."""
import hashlib
import struct
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def branch(source,target):
    delta=target-(source+4)
    if delta&1 or not -(1<<24)<=delta<(1<<24):
        raise ValueError('Thumb branch target out of range/alignment')
    value=delta&0x1ffffff
    s=(value>>24)&1;i1=(value>>23)&1;i2=(value>>22)&1
    return struct.pack('<HH',0xf000|(s<<10)|((value>>12)&0x3ff),
                       0x9000|((1^i1^s)<<13)|((1^i2^s)<<11)|((value>>1)&0x7ff))


def hooks(image,frame,loop,tail):
    if hashlib.sha256(image).hexdigest()!=STOCK_SHA:
        raise ValueError('expected pinned stock image')
    if not (0x200020a4<=frame<0x20004000 and 0x1001731c<=loop<0x10018000
            and 0x1402d000<=tail<0x14030000) or (frame|loop|tail)&1:
        raise ValueError('expected aligned experimental section addresses')
    elements=parse_primary_elements(image)
    def raw(a,n):
        e=next(e for e in elements if e.destination<=a and a+n<=e.runtime_end)
        p=e.file_offset_for_runtime(a)
        return image[p:p+n]
    if raw(0x10013068,4)!=struct.pack('<I',0x10012801):
        raise ValueError('constructor task literal mismatch')
    # Replace the complete LDR+BL pair; never leave half an instruction.
    if raw(0x1001280c,6)!=bytes.fromhex('a24871f02cfe') or raw(0x10012f64,8)!=bytes.fromhex('014b00221a604fe4'):
        raise ValueError('stock loop/tail bytes mismatch')
    return {0x10013068:struct.pack('<I',frame|1),
            0x1001280c:branch(0x1001280c,loop)+bytes.fromhex('00bf'),
            0x10012f64:bytes.fromhex('dff800f0')+struct.pack('<I',tail|1)}
