import struct
import subprocess
from pathlib import Path
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
sys.path.insert(0,str(ROOT/"tools"))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target
SITES=((0x10082FE8,4,"__reply_patch_load"),(0x100829D6,4,"__close_patch_load"),
       (0x10082BD4,4,"__model_patch_load"),(0x100824CC,4,"__fixed_patch_load"),
       (0x100824FA,4,"__streamed_patch_load"),(0x1008257A,4,"__notification_patch_load"),
       (0x10082288,10,"__id_patch_load"))

def build(path,profile="root"):
    subprocess.run(["bash",str(ROOT/"tools/build_phase8_reader_agent.sh"),str(path),profile],check=True)
    symbols={p[2]:int(p[0],16)&~1 for row in subprocess.check_output(
        ["llvm-nm",str(path/"reader-agent.elf")],text=True).splitlines()
        if len(p:=row.split())==3}
    return (path/"reader-agent.bin").read_bytes(),symbols

def call(uc,entry,mailbox,command,data,length):
    stop=0x1009FFF0
    uc.reg_write(UC_ARM_REG_R0,mailbox);uc.reg_write(UC_ARM_REG_R1,command)
    uc.reg_write(UC_ARM_REG_R2,data);uc.reg_write(UC_ARM_REG_R3,length)
    uc.reg_write(UC_ARM_REG_SP,0x20008000);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(entry|1,stop,count=500000)
    return uc.reg_read(UC_ARM_REG_R0)

def call4(uc,entry,r0,r1,r2,r3):
    stop=0x1009FFF0
    for register,value in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),
                              (r0,r1,r2,r3)):
        uc.reg_write(register,value)
    uc.reg_write(UC_ARM_REG_SP,0x20008000);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(entry|1,stop,count=500000)
    return uc.reg_read(UC_ARM_REG_R0)

def machine(tmp_path,profile="root"):
    image,symbols=build(tmp_path/"build",profile)
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS);uc.mem_map(0x10000000,0xA0000);uc.mem_map(0x20000000,0x10000)
    uc.mem_write(0x20002400,image)
    raw=stock_bytes()
    originals={}
    for address,length,_ in SITES:
        originals[address]=raw(address,length);uc.mem_write(address,originals[address])
    root=0x10004368
    uc.mem_write(0x100041B0,struct.pack("<I",root))
    uc.mem_write(root,struct.pack("<4I",0,0x00314000,0,0xffffffff))
    service=[0xffffffff,root,0x10006940,8,8]
    uc.mem_write(0x100162C4,struct.pack("<5I",*service))
    keys=(0x25d,0x399,0x25f,0x260,0x39a,0x39b,0x261,0x262)
    tags=(3,1,2,3,1,1,1,3)
    descriptors=b"".join(struct.pack("<IB3xIII",key,tag,index+1,0,0)
                           for index,(key,tag) in enumerate(zip(keys,tags)))
    uc.mem_write(0x10006940,descriptors)
    guitar=0x10004388
    uc.mem_write(0x100162C4+20,struct.pack("<5I",0x254,guitar,0x10006EB0,25,25))
    uc.mem_write(guitar,struct.pack("<8I",0,0x0031406f,root,13,348,0,0,0))
    guitar_keys=(0x214,0x237,0x21c,0x212,0x210,0x216,0x238,0x239,0x23a,
                 0x23b,0x23c,0x23d,0x23e,0x23f,0x240,0x241,0x242,0x243,
                 0x244,0x245,0x246,0x247,0x248,0x249,0x24a)
    guitar_tags=(3,1,3,3,3,3,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,2,2,2)
    guitar_descriptors=b"".join(struct.pack("<IB3xIII",key,tag,index+1,0,0)
        for index,(key,tag) in enumerate(zip(guitar_keys,guitar_tags)))
    uc.mem_write(0x10006EB0,guitar_descriptors)
    if profile in ("rate","system","pben"):
        uc.mem_write(0x10003F74,struct.pack("<I",0x10003F7C))
        uc.mem_write(0x10004138,struct.pack("<I",3))
        uc.mem_write(0x10003FCC,struct.pack("<8I",0x10008A0C,512,0,0,0,0,0,0))
    near=bytes((i*37+11)&0xff for i in range(symbols["__reader_exec_end"]-symbols["__reader_exec_start"]))
    uc.mem_write(symbols["__reader_exec_start"],near)
    mailbox,data,length=0x20006000,0x20006200,0x20006100
    uc.mem_write(mailbox,struct.pack("<8I",0x3142584D,1,9,0,0,0,0,0));uc.mem_write(length,struct.pack("<I",64))
    return uc,image,symbols,originals,near,mailbox,data,length

def test_install_and_reverse_restore_are_byte_exact(tmp_path):
    uc,image,s,originals,near,mailbox,data,length=machine(tmp_path)
    before={a:bytes(uc.mem_read(a,n)) for a,n,_ in SITES}
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    assert struct.unpack("<I",uc.mem_read(mailbox+12,4))[0]==2
    reader=image[s["__reader_load_start"]-0x20002400:s["__reader_load_end"]-0x20002400]
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(reader)))==reader
    for address,n,load_name in SITES:
        replacement=image[s[load_name]-0x20002400:s[load_name]-0x20002400+n]
        assert bytes(uc.mem_read(address,n))==replacement
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near
    assert {a:bytes(uc.mem_read(a,n)) for a,n,_ in SITES}==before==originals
    assert struct.unpack("<I",uc.mem_read(mailbox+12,4))[0]==0

def test_preflight_mismatch_installs_nothing(tmp_path):
    uc,_image,s,originals,near,mailbox,data,length=machine(tmp_path)
    uc.mem_write(SITES[3][0],b"BAD!")
    before={a:bytes(uc.mem_read(a,n)) for a,n,_ in SITES}
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==9
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near
    assert {a:bytes(uc.mem_read(a,n)) for a,n,_ in SITES}==before
    assert struct.unpack("<I",uc.mem_read(mailbox+12,4))[0]==0
    assert before[SITES[3][0]]!=originals[SITES[3][0]]

def test_stop_refuses_inflight_then_restores(tmp_path):
    uc,_image,s,_originals,near,mailbox,data,length=machine(tmp_path)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(s["tt_probe_state"],struct.pack("<I",2))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==7
    assert bytes(uc.mem_read(s["__reader_exec_start"],4))!=near[:4]
    uc.mem_write(s["tt_probe_state"],struct.pack("<I",0))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near

def test_header_capabilities_and_repeated_start_are_bounded(tmp_path):
    uc,image,s,_originals,near,mailbox,data,length=machine(tmp_path)
    magic,abi,image_length,entry_offset,capabilities,*reserved=struct.unpack("<8I",image[:32])
    assert (magic,abi,image_length,entry_offset,capabilities)==(
        0x31544741,1,len(image),32,7)
    assert reserved==[0,0,0]
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,1,data,length)==0
    reply=bytes(uc.mem_read(data,28))
    assert reply[:4]==b"P8R1"
    assert struct.unpack("<6I",reply[4:])==(
        s["__reader_exec_start"],s["__reader_exec_end"]-s["__reader_exec_start"],
        s["__reader_load_start"],s["__reader_load_end"]-s["__reader_load_start"],
        s["__reader_state_start"],s["__reader_state_end"]-s["__reader_state_start"])
    assert struct.unpack("<I",uc.mem_read(length,4))[0]==28
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    installed=bytes(uc.mem_read(s["__reader_exec_start"],len(near)))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==6
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==installed
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near

def test_build_is_deterministic_and_has_no_relocations(tmp_path):
    image1,_=build(tmp_path/"one")
    image2,_=build(tmp_path/"two")
    assert image1==image2
    relocations=subprocess.check_output(
        ["llvm-readelf","-r",str(tmp_path/"one"/"reader-agent.elf")],text=True)
    assert "There are no relocations in this file" in relocations

def test_every_installed_branch_targets_its_linked_hook(tmp_path):
    uc,image,s,_originals,_near,mailbox,data,length=machine(tmp_path)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    expected=("tt_probe_reply_intercept","tt_probe_close_intercept",
              "tt_probe_model_intercept","tt_probe_fixed_hook",
              "tt_probe_streamed_hook","tt_probe_notification_hook",
              "tt_probe_stock_id_step")
    for (address,_n,_load_name),name in zip(SITES,expected):
        first,second=struct.unpack("<HH",uc.mem_read(address,4))
        assert branch_target(address,first,second,include_tail=True)==s[name]

def test_stale_noload_state_is_generation_scoped(tmp_path):
    uc,_image,s,_originals,near,mailbox,data,length=machine(tmp_path)
    uc.mem_write(s["__reader_state_start"],struct.pack("<I",0x12345678))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    installed=bytes(uc.mem_read(s["__reader_exec_start"],len(near)))
    uc.mem_write(mailbox+8,struct.pack("<I",10))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==installed
    uc.mem_write(mailbox+8,struct.pack("<I",9))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near

def test_invalid_root_policy_rolls_back_every_patch(tmp_path):
    uc,_image,s,originals,near,mailbox,data,length=machine(tmp_path)
    uc.mem_write(0x100041B0,struct.pack("<I",0))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==12
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near
    assert {a:bytes(uc.mem_read(a,n)) for a,n,_ in SITES}==originals

def test_usb_query_abi_contains_disconnected_result_without_live_binding(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x100,data,length)==0
    request=bytes(uc.mem_read(data,16))
    assert request[:4]==b"RQP1"
    prepared,submitted,request_id=struct.unpack("<IiI",request[4:])
    assert (prepared,submitted,request_id)==(1,-2,0x80000000)
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x110,data,length)==0
    result=bytes(uc.mem_read(data,20))
    assert result[:4]==b"RQR1"
    phase,result_id,error,value=struct.unpack("<IIiI",result[4:])
    assert (phase,result_id,error,value)==(6,request_id,0,0)

def test_journaled_output_write_and_stop_restore(tmp_path):
    uc,_image,s,_originals,near,mailbox,data,length=machine(tmp_path)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    selector,request_id,original=3,0x80000000,1
    uc.mem_write(s["tt_probe_state"],struct.pack("<IIIIIiI",
        3,request_id,request_id,0,5000,0,original))
    uc.mem_write(s["runtime"]+4,struct.pack("<II",16+selector,request_id))
    writes=[]
    def setter(u,address,_size,_user):
        if address!=0x100879E8:return
        root=u.reg_read(UC_ARM_REG_R0);descriptor=u.reg_read(UC_ARM_REG_R1)
        scalar=u.reg_read(UC_ARM_REG_R2)
        writes.append((root,descriptor,struct.unpack("<f",u.mem_read(scalar,4))[0]))
        u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,setter)
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x118,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"RQA1"
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x120+selector,data,length)==0
    assert bytes(uc.mem_read(data,16))==b"RQW1"+struct.pack("<iII",0,1,0)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
    assert writes==[(0x10004368,0x10006940+20*6,0.0),
                    (0x10004368,0x10006940+20*6,1.0)]
    assert bytes(uc.mem_read(s["__reader_exec_start"],len(near)))==near

def test_journaled_guitar_enable_uses_dedicated_wrapper(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    selector,request_id=4,0x80000000
    uc.mem_write(s["tt_probe_state"],struct.pack("<IIIIIiI",
        3,request_id,request_id,0,5000,0,1))
    uc.mem_write(s["runtime"]+4,struct.pack("<II",16+selector,request_id))
    writes=[]
    def setter(u,address,_size,_user):
        if address!=0x1008807E:return
        writes.append(u.reg_read(UC_ARM_REG_R0))
        u.reg_write(UC_ARM_REG_R0,0);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,setter)
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x118,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x124,data,length)==0
    assert bytes(uc.mem_read(data,16))==b"RQW1"+struct.pack("<iII",0,1,0)
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x130,data,length)==0
    assert bytes(uc.mem_read(data,16))==b"RQX1"+struct.pack("<iII",0,4,1)
    assert writes==[0,1]

def test_guitar_profile_journals_fixed_guitarproc_selector(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path,"guitar")
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,1,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P8G1"
    selector,request_id=8,0x80000000
    uc.mem_write(s["tt_probe_state"],struct.pack("<IIIIIiI",
        3,request_id,request_id,0,5000,0,1))
    uc.mem_write(s["runtime"]+4,struct.pack("<II",16+selector,request_id))
    writes=[]
    def setter(u,address,_size,_user):
        if address!=0x10088028:return
        writes.append(tuple(u.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2)))
        u.reg_write(UC_ARM_REG_R0,4);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,setter)
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x118,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x120+selector,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x130,data,length)==0
    assert writes==[(1,0x245,0),(1,0x245,1)]

def test_rate_profile_publishes_exact_12_byte_query_and_accepts_correlated_reply(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path,"rate")
    kicks=[]
    def kick(u,address,_size,_user):
        if address!=0x1000A1E8:return
        kicks.append((u.reg_read(UC_ARM_REG_R0),u.reg_read(UC_ARM_REG_R1)))
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,kick)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,1,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P8S1"
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x100,data,length)==0
    prepared,submitted,request_id=struct.unpack("<IiI",uc.mem_read(data+4,12))
    assert (prepared,submitted,request_id)==(1,12,0x80000000)
    assert bytes(uc.mem_read(0x10008A0C,12))==struct.pack(
        "<III",0x20000001,request_id,3)
    metadata=struct.unpack("<8I",uc.mem_read(0x10003FCC,32))
    assert metadata==(0x10008A0C,512,0,12,0,0,12,12)
    assert kicks==[(0x10003F7C,0)]
    record,payload=0x20006400,0x20006500
    uc.mem_write(record,struct.pack("<IIII",request_id,4,payload,512))
    uc.mem_write(payload,struct.pack("<I",48000))
    assert call4(uc,s["tt_probe_reply_dispatch"],0x10003F60,record,payload,512)==2
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x110,data,length)==0
    assert bytes(uc.mem_read(data,20))==b"RQR1"+struct.pack(
        "IIiI",3,request_id,0,48000)

def test_rate_profile_rejects_wrong_selector_without_state_change(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path,"rate")
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    before=bytes(uc.mem_read(s["tt_probe_state"],28))
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x101,data,length)==2
    assert bytes(uc.mem_read(s["tt_probe_state"],28))==before

def test_system_profile_maps_only_four_recognized_read_queries(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path,"system")
    def kick(u,address,_size,_user):
        if address==0x1000A1E8:
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,kick)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,1,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P8Q1"
    for selector,(query,value) in enumerate(zip((3,1,2,12),(48000,64,25,7))):
        uc.mem_write(length,struct.pack("<I",64))
        assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x100+selector,data,length)==0
        prepared,submitted,request_id=struct.unpack("<IiI",uc.mem_read(data+4,12))
        assert (prepared,submitted)==(1,12)
        assert bytes(uc.mem_read(0x10008A0C+selector*12,12))==struct.pack(
            "<III",0x20000001,request_id,query)
        record,payload=0x20006400,0x20006500
        uc.mem_write(record,struct.pack("<IIII",request_id,4,payload,512))
        uc.mem_write(payload,struct.pack("<I",value))
        assert call4(uc,s["tt_probe_reply_dispatch"],0x10003F60,record,payload,512)==2
        uc.mem_write(length,struct.pack("<I",64))
        assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x110,data,length)==0
        assert struct.unpack("<IIiI",uc.mem_read(data+4,16))==(3,request_id,0,value)
    before=bytes(uc.mem_read(s["tt_probe_state"],28))
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x104,data,length)==2
    assert bytes(uc.mem_read(s["tt_probe_state"],28))==before
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0

def test_pben_profile_maps_only_four_read_only_pben_queries(tmp_path):
    uc,_image,s,_originals,_near,mailbox,data,length=machine(tmp_path,"pben")
    def kick(u,address,_size,_user):
        if address==0x1000A1E8:
            u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    uc.hook_add(UC_HOOK_CODE,kick)
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,1,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P8B1"
    for selector,(query,value) in enumerate(zip((4,5,6,7),
                                                (0,0x123456,0,0x3fffffff))):
        uc.mem_write(length,struct.pack("<I",64))
        assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x100+selector,data,length)==0
        prepared,submitted,request_id=struct.unpack("<IiI",uc.mem_read(data+4,12))
        assert (prepared,submitted)==(1,12)
        assert bytes(uc.mem_read(0x10008A0C+selector*12,12))==struct.pack(
            "<III",0x20000001,request_id,query)
        record,payload=0x20006400,0x20006500
        uc.mem_write(record,struct.pack("<IIII",request_id,4,payload,512))
        uc.mem_write(payload,struct.pack("<I",value))
        assert call4(uc,s["tt_probe_reply_dispatch"],0x10003F60,record,payload,512)==2
        uc.mem_write(length,struct.pack("<I",64))
        assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x110,data,length)==0
        assert struct.unpack("<IIiI",uc.mem_read(data+4,16))==(3,request_id,0,value)
    before=bytes(uc.mem_read(s["tt_probe_state"],28))
    uc.mem_write(length,struct.pack("<I",64))
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,0x104,data,length)==2
    assert bytes(uc.mem_read(s["tt_probe_state"],28))==before
    assert call(uc,s["tt_phase8_reader_agent"],mailbox,4,data,length)==0
