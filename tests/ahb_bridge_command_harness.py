"""Execute packaged bridge state operations; reject any SD or MMIO operation."""
import struct
import zlib
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
from amplifi_loader_elements import parse_primary_elements
from slot_bridge_v3 import validate_main_slot_envelope


def verify_commands(image,entry,original_image,ahb_word=False,dsp_tx=False,service_word=False,monitor_entry=None):
    uc = Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x10080000,0xa000)
    uc.mem_map(0x20000000,0x4000)
    for e in parse_primary_elements(image):
        uc.mem_write(e.destination,image[e.data_offset:e.data_end])
    state,out,actual,sp,stop = 0x200020a4,0x10002000,0x10002100,0x10006000,0x10001000
    uc.mem_write(state-1,b'\xa5')
    if monitor_entry is None:
        uc.mem_write(state+548,b'\xa5')
    # An AHB executable may start exactly at the state boundary. Preserve it
    # instead of overwriting its first instruction with a synthetic sentinel.
    protected_tail = bytes(uc.mem_read(state+548,0x20004000-state-548))
    disk, operations = None, []
    fail_write = None
    def code(machine,address,size,user):
        if address not in (0x1000d09c,0x1000d184):
            return
        assert disk is not None, 'unexpected SD transfer'
        pointer,sector,count = [machine.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)]
        assert pointer == state+36 and count == 1
        assert sector in disk
        if address == 0x1000d184 and sector == fail_write:
            operations.append(('failed-write',sector))
            machine.reg_write(UC_ARM_REG_R0,0xfffffff9)
            machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
            return
        if address == 0x1000d09c:
            machine.mem_write(pointer,disk[sector])
            operations.append(('read',sector))
        else:
            disk[sector] = bytes(machine.mem_read(pointer,512))
            operations.append(('write',sector))
        machine.reg_write(UC_ARM_REG_R0,0)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        assert (state <= address and address+size <= state+548 or
                out <= address and address+size <= out+64 or
                actual <= address and address+size <= actual+2 or
                sp-256 <= address and address+size <= sp)
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    def request(command,direction=0x40,length=0,phase=1,packet=0,body=None,function_entry=None):
        if body is not None:
            assert len(body) == length <= 64
            uc.mem_write(out,body)
        uc.mem_write(sp,struct.pack('<I',phase))
        uc.mem_write(actual,b'\xef\xbe')
        for reg,value in ((UC_ARM_REG_R0,command<<16|0x6900|direction),
                          (UC_ARM_REG_R1,length<<16|packet),(UC_ARM_REG_R2,out),
                          (UC_ARM_REG_R3,actual),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
            uc.reg_write(reg,value)
        uc.emu_start((entry if function_entry is None else function_entry)|1,stop,count=50000000)
        assert uc.reg_read(UC_ARM_REG_PC) == stop
        assert uc.reg_read(UC_ARM_REG_SP) == sp
        assert uc.reg_read(UC_ARM_REG_R0) == 1
        assert bytes(uc.mem_read(state-1,1)) == b'\xa5'
        assert bytes(uc.mem_read(state+548,len(protected_tail))) == protected_tail
    def status(error):
        before = bytes(uc.mem_read(state,548))
        request(0x15,0xc0,32)
        assert bytes(uc.mem_read(actual,2)) == b'\x20\0'
        assert struct.unpack('<8I',uc.mem_read(out,32)) == (0x33425454,0,error,0,0,0,0x40000,0x50000)
        assert bytes(uc.mem_read(state,548)) == before
    def observe_ahb():
        if monitor_entry is not None:
            before = bytes(uc.mem_read(state,548))
            prior_operations = list(operations)
            request(1,0xc0,64,packet=42,function_entry=monitor_entry)
            assert bytes(uc.mem_read(actual,2)) == b'\x14\0'
            assert bytes(uc.mem_read(out,20)) == bytes.fromhex('54544d31010100002a00040050494e47955d9243')
            assert bytes(uc.mem_read(state,548)) == before
            assert operations == prior_operations
        if service_word:
            before = bytes(uc.mem_read(state,548))
            prior_operations = list(operations)
            for index in (0,127,128,600):
                address = 0x10004368+index*4 if index<128 else 0x10006940+(index-128)*4
                uc.mem_write(address,struct.pack('<I',0xdeadbeef))
                request(0x2d,0xc0,12,packet=index)
                assert bytes(uc.mem_read(actual,2)) == b'\x0c\0'
                assert bytes(uc.mem_read(out,12)) == b'SWV1'+struct.pack('<II',index,0xdeadbeef)
            assert bytes(uc.mem_read(state,548)) == before
            assert operations == prior_operations
        if dsp_tx:
            before = bytes(uc.mem_read(0x20000000,0x4000))
            metadata = struct.pack('<8I',0x10008a0c,512,0,16,0,0,16,16)
            uc.mem_write(0x10003fcc,metadata)
            prior_operations = list(operations)
            request(0x29,0xc0,36)
            assert bytes(uc.mem_read(actual,2)) == b'\x24\0'
            assert bytes(uc.mem_read(out,36)) == b'DTX1'+metadata
            assert bytes(uc.mem_read(0x10003fcc,32)) == metadata
            assert bytes(uc.mem_read(0x20000000,0x4000)) == before
            assert operations == prior_operations
        if not ahb_word:
            return
        before = bytes(uc.mem_read(0x20000000,0x4000))
        prior_operations = list(operations)
        # State magic, status/error, sector-buffer boundaries, padding and
        # the final admitted word must all use the relocated live contents.
        for index in (0,1,2,8,9,136,137,2006):
            expected = bytes(uc.mem_read(state+index*4,4))
            request(0x2c,0xc0,12,packet=index)
            assert bytes(uc.mem_read(actual,2)) == b'\x0c\0'
            assert bytes(uc.mem_read(out,12)) == b'AHW1'+struct.pack('<I',index)+expected
        assert bytes(uc.mem_read(0x20000000,0x4000)) == before
        assert operations == prior_operations
    status(0)
    observe_ahb()
    request(0x11,phase=2,length=1)  # write without begin
    status(4)
    observe_ahb()
    request(0x14)
    status(0)
    request(0x10,phase=2,length=7)  # invalid begin: no SD read
    status(3)
    request(0x14)
    request(0x12)  # verify while idle
    status(4)
    request(0x14)
    assert bytes(uc.mem_read(state,548)) == b'TTB3'+bytes(544)
    def envelope(payload):
        value = struct.pack('<4I',0x56112603,0x02610000,zlib.crc32(payload),len(payload))+bytes(496)+payload
        assert validate_main_slot_envelope(value) == payload
        return value
    target = envelope(image)
    sectors = (len(target)+511)//512
    # Distinct active payload, valid outer header; begin checks its identity CRC.
    active_envelope = envelope(original_image)
    assert active_envelope != target
    active = active_envelope+bytes(sectors*512-len(active_envelope))
    disk = {0x40000+i:active[i*512:(i+1)*512] for i in range(sectors)}
    disk.update({0x50000+i:bytes(512) for i in range(sectors)})
    original = dict(disk)
    request(0x10,length=8,phase=2,body=struct.pack('<II',len(target),zlib.crc32(original_image)))
    for packet,offset in enumerate(range(0,len(target),64)):
        body = target[offset:offset+64]
        request(0x11,length=len(body),phase=2,packet=packet,body=body)
    assert all(disk[i] == original[i] for i in range(0x40000,0x40000+sectors))
    assert b''.join(disk[0x50000+i] for i in range(sectors))[:len(target)] == target
    request(0x12)
    assert struct.unpack('<II',uc.mem_read(state+4,8)) == (2,0)
    assert all(disk[i] == original[i] for i in range(0x40000,0x40000+sectors))
    operations.clear()
    fail_write = 0x40002
    request(0x13,length=4,phase=2,body=b'CMIT')
    assert struct.unpack('<II',uc.mem_read(state+4,8)) == (2,6)
    assert disk[0x40000] == original[0x40000]
    assert disk[0x40001] == disk[0x50001]
    assert all(disk[i] == original[i] for i in range(0x40002,0x40000+sectors))
    assert [s for k,s in operations if k == 'write'] == [0x40001]
    assert [s for k,s in operations if k == 'failed-write'] == [0x40002]
    fail_write = None
    operations.clear()
    request(0x13,length=4,phase=2,body=b'CMIT')
    assert struct.unpack('<II',uc.mem_read(state+4,8)) == (3,0)
    writes = [sector for kind,sector in operations if kind == 'write']
    assert writes == [0x40000+i for i in range(1,sectors)]+[0x40000]
    assert b''.join(disk[0x40000+i] for i in range(sectors))[:len(target)] == target
    observe_ahb()
    # Restore the exact prior envelope while continuing to execute the
    # relocated bridge; this models USB rollback before the next reboot.
    request(0x14)
    active_before_rollback = {i:disk[i] for i in range(0x40000,0x40000+sectors)}
    request(0x10,length=8,phase=2,body=struct.pack('<II',len(active_envelope),zlib.crc32(image)))
    for packet,offset in enumerate(range(0,len(active_envelope),64)):
        body = active_envelope[offset:offset+64]
        request(0x11,length=len(body),phase=2,packet=packet,body=body)
    request(0x12)
    assert struct.unpack('<II',uc.mem_read(state+4,8)) == (2,0)
    assert all(disk[i] == value for i,value in active_before_rollback.items())
    operations.clear()
    request(0x13,length=4,phase=2,body=b'CMIT')
    restored_sectors = (len(active_envelope)+511)//512
    assert [s for k,s in operations if k == 'write'] == [0x40000+i for i in range(1,restored_sectors)]+[0x40000]
    restored = b''.join(disk[0x40000+i] for i in range(restored_sectors))[:len(active_envelope)]
    assert restored == active_envelope
    assert validate_main_slot_envelope(restored) == original_image
    assert struct.unpack('<II',uc.mem_read(state+4,8)) == (3,0)
    observe_ahb()
