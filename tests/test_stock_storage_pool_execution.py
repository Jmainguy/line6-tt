"""Execute stock fixed storage-pool construction/pop; no SD controller model."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from unicorn import UC_HOOK_MEM_WRITE
from test_tt_bootloader_stream_execution import stream_machine
from amplifi_loader_elements import parse_primary_elements



def test_storage_pool_is_six_fixed_sectors_without_ahb_fallback():
    image = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    uc,call,_,_,_,_ = stream_machine()
    for element in parse_primary_elements(image):
        uc.mem_write(element.destination,image[element.data_offset:element.data_end])
    context, backing, length, sp = 0x100086e8,0x10007ad8,3080,0x10007000
    assert bytes(uc.mem_read(0x1000d2c2,20)) == bytes.fromhex(
        '40f60843009303484ff400710022024b07f0bff8')
    assert struct.unpack('<II',uc.mem_read(0x1000d2d8,8)) == (context,backing)
    uc.mem_write(backing-1,b'\xa5'*(length+2))
    uc.mem_write(0x200020a4,b'\x6b'*8028)
    uc.mem_write(sp,struct.pack('<I',length))
    def writes(machine,access,address,size,value,user):
        assert (backing <= address and address+size <= backing+length or
                context <= address and address+size <= context+0x24 or
                sp-256 <= address and address+size <= sp)
    uc.hook_add(UC_HOOK_MEM_WRITE,writes)
    # Arguments pinned by stock call at 1000d2c2..1000d2d2.
    call(0x10014454,context,512,0,backing)
    allocations = [call(0x100143dc,context) for _ in range(7)]
    assert allocations == [backing+8+i*512 for i in range(6)]+[0]
    for pointer in allocations[:-1]:
        assert backing+8 <= pointer and pointer+512 <= backing+length
    assert call(0x100143dc,context) == 0
    # Return one entry, then exhaust again: no heap/other-bank fallback.
    call(0x100143f2,context,allocations[2])
    assert call(0x100143dc,context) == allocations[2]
    assert call(0x100143dc,context) == 0
    assert bytes(uc.mem_read(backing-1,1)) == bytes(uc.mem_read(backing+length,1)) == b'\xa5'
    assert bytes(uc.mem_read(0x200020a4,8028)) == b'\x6b'*8028
