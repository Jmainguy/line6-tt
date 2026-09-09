"""TT buffered stream instructions; SD block I/O modeled, no physical writes."""
import struct
import sys
from pathlib import Path

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from tt_bootloader_map import BootImage


def stream_machine(fail_block=None, image=None):
    boot = BootImage((ROOT/'evidence/acquisitions/u6-20260831/u6-first.bin').read_bytes())
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x14000000,0x80000)
    # Extra pages are emulator-only sentinel backing, not physical RAM claims.
    uc.mem_map(0x1007f000,0xc000)
    uc.mem_map(0x20000000,0x5000)
    uc.mem_write(0x14000000,boot.data)
    uc.mem_write(boot.destination,boot.raw_ram(boot.destination,boot.end-boot.destination))
    obj, buf, out, sp, stop = 0x10005000,0x10006000,0x10008000,0x10007000,0x10004000
    disk = (bytes((i*37+i//512) & 255 for i in range(8192)) if image is None
            else bytes(1024)+image+bytes(1024))
    reads = []

    def hook(machine,address,size,user):
        if address == 0x14001118:
            pytest.fail('clean read/seek path attempted SD write')
        if address != 0x14000f34:
            return
        dest, block, count = [machine.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
        reads.append((block,count))
        assert dest == buf and count == 1
        assert (block+count)*512 <= len(disk)
        if block == fail_block:
            machine.reg_write(UC_ARM_REG_R0,0xfffffff9)
        else:
            machine.mem_write(dest,disk[block*512:(block+count)*512])
            machine.reg_write(UC_ARM_REG_R0,0)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE,hook)

    def call(address,*args):
        for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args):
            uc.reg_write(r,v)
        uc.reg_write(UC_ARM_REG_SP,sp)
        uc.reg_write(UC_ARM_REG_LR,stop|1)
        uc.emu_start(address|1,stop,count=20000000)
        assert uc.reg_read(UC_ARM_REG_PC) == stop
        assert uc.reg_read(UC_ARM_REG_SP) == sp
        return uc.reg_read(UC_ARM_REG_R0)

    assert call(0x14000484,obj,buf,0,2) == 0
    table = struct.unpack('<I',uc.mem_read(obj,4))[0]
    assert table == 0x14001718
    assert struct.unpack('<4I',uc.mem_read(table,16)) == (0x140002e5,0x14000371,0x140003fd,0x140002c5)
    return uc,call,obj,out,disk,reads


@pytest.mark.parametrize('offset,length', [(0,0),(0,128),(383,128),(384,128),(385,128),(511,128),(512,128),(1000,700)])
def test_real_seek_and_read_cross_sectors_without_logical_eof(offset,length):
    uc,call,obj,out,disk,reads = stream_machine()
    assert call(0x140003fc,obj,offset,0) == 0
    uc.mem_write(out-1,b'\xa5'*(length+2))
    assert call(0x140002e4,obj,out,length) == length
    assert bytes(uc.mem_read(out,length)) == disk[1024+offset:1024+offset+length]
    assert bytes(uc.mem_read(out-1,1)) == bytes(uc.mem_read(out+length,1)) == b'\xa5'
    # Even exact end-of-buffer reads eagerly fetch the next physical block.
    assert reads[-1][0] == 2+(offset+length)//512


def test_eager_next_block_failure_returns_error_after_output_was_copied():
    uc,call,obj,out,disk,reads = stream_machine(fail_block=3)
    assert call(0x140003fc,obj,384,0) == 0
    assert call(0x140002e4,obj,out,128) == 0xfffffff9
    assert bytes(uc.mem_read(out,128)) == disk[1408:1536]
    assert reads == [(2,1),(3,1)]


@pytest.mark.parametrize('extra', [0, 1, 268, 8028])
@pytest.mark.parametrize('source', ['evidence/derived/l6ia/image-00-decoded.bin',
    'evidence/acquisitions/u6-20260831/installed-flash-page-v5-image-00.bin'])
def test_real_stream_validator_and_loader_compose_for_ahb_extension(extra,source):
    from amplifi_loader_elements import parse_primary_elements
    from probe_ahb_element_extension import extend_for_offline_test
    stock = source if isinstance(source, bytes) else (ROOT/source).read_bytes()
    payload = bytes((i*19+3)&255 for i in range(extra))
    image = extend_for_offline_test(stock,payload) if extra else stock
    uc,call,obj,out,disk,reads = stream_machine(image=image)
    flag, header = out, out+16
    assert call(0x10000fb8,obj,flag,header) == 0
    assert struct.unpack('<I',uc.mem_read(flag,4))[0] == 1
    assert bytes(uc.mem_read(header,52)) == image[:52]
    elements = parse_primary_elements(image)
    for e in elements:
        uc.mem_write(e.destination-1,b'\xa5'*(e.length+2))
    assert call(0x10000ccc,obj,header) == 0
    for e in elements:
        assert bytes(uc.mem_read(e.destination,e.length)) == image[e.data_offset:e.data_end]
        assert bytes(uc.mem_read(e.destination-1,1)) == bytes(uc.mem_read(e.runtime_end,1)) == b'\xa5'
    if extra:
        assert bytes(uc.mem_read(0x200020a4,extra)) == payload
    # Observed physical reads stay inside the image's allocated sector envelope;
    # the secondary body supplies the primary reader's final overread bytes.
    assert max((block+count)*512 for block,count in reads) <= 1024+len(image)
    # Continue from the real boot handoff through stock argument preservation,
    # BSS zero, guard fill and system-register initialization. Stop BEFORE the
    # task constructor: this is an early-startup bound, not full runtime proof.
    uc.mem_map(0xe000e000,0x2000)
    before = bytes(uc.mem_read(0x20000000,0x4000))
    second = bytes(uc.mem_read(0x10080000,0xa000))
    stores = []
    def writes(machine,access,address,size,value,user):
        stores.append((address,size))
        assert (0x10000000 <= address and address+size <= 0x10008edc or
                address in (0x10016274,0x10016214,0x1001627c) and size == 4 or
                0x1001711c <= address and address+size <= 0x1001731c or
                address in (0xe000ed08,0xe000ed20) and size == 4)
    early_hook = uc.hook_add(UC_HOOK_MEM_WRITE,writes)
    entry,base,length = struct.unpack_from('<III',image,0x14)
    for r,v in ((UC_ARM_REG_R0,entry),(UC_ARM_REG_R1,base),(UC_ARM_REG_R2,length)):
        uc.reg_write(r,v)
    uc.emu_start(0x14000249,0x100094c8,count=1000000)
    assert uc.reg_read(UC_ARM_REG_PC) == 0x100094c8
    assert bytes(uc.mem_read(0x20000000,0x4000)) == before
    assert bytes(uc.mem_read(0x10080000,0xa000)) == second
    assert bytes(uc.mem_read(0x10000000,0x8edc)) == bytes(0x8edc)
    assert bytes(uc.mem_read(0x1001711c,0x200)) == b'\xff'*0x200
    assert struct.unpack('<I',uc.mem_read(0xe000ed08,4))[0] == 0x10008f00
    assert len(stores) > 0x8edc
    uc.hook_del(early_hook)
    task_stores = []
    def task_writes(machine,access,address,size,value,user):
        task_stores.append((address,size))
        assert (0x10000000 <= address and address+size <= 0x10008edc or
                0x10016b1c <= address and address+size <= 0x1001731c or
                address == 0x10009150 and size == 4 or
                address in (0xe000e010,0xe000e014) and size == 4)
    uc.hook_add(UC_HOOK_MEM_WRITE,task_writes)
    # Exact initial-task entry comes from the stock literal at 1000913c.
    first = elements[0]
    initial_task = struct.unpack_from('<I',image,first.file_offset_for_runtime(0x1000913c))[0]
    assert initial_task == 0x10080219
    uc.emu_start(0x100094c9,initial_task & ~1,count=1000000)
    assert uc.reg_read(UC_ARM_REG_PC) == initial_task & ~1
    assert task_stores
    assert bytes(uc.mem_read(0x20000000,0x4000)) == before
    assert bytes(uc.mem_read(0x10080000,0xa000)) == second
