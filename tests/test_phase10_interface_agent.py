import struct
import subprocess
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

ROOT=Path(__file__).resolve().parents[1]
STACK_BASE=0x20003800
STACK_BYTES=0x800
USB_PLAYBACK_DESCRIPTORS=(0x2000d400,0x2000d480)
USB_CAPTURE_DESCRIPTORS=(0x2000d800,0x2000d880)
PROPERTIES=(0x399,0x39a,0x39b,0x261,0x25f)
EFFECTS=(0x240,0x23f,0x23e,0x23d,0x23c,0x241,0x242,0x243,0x245,0x246)
TONE_PROPERTIES=(0x214,0x216,0x210,0x212,0x237,0x238,0x239,0x23a,0x23b,
    0x23c,0x241,0x242,0x243,0x240,0x23f,0x23e,0x23d,0x21c,0x245,0x246,
    0x248,0x249,0x24a)
TONE_TAGS=(3,3,3,3,1,1,1,1,1,1,1,1,1,1,1,1,1,3,1,1,2,2,2)
MASTER_WORDS=(0x00000000,0x3db851ec,0x3dd70a3d,0x3deb851f,0x3e23d70a,0x3e4ccccd,0x3e75c28f,
    0x3e8f5c29,0x3ea3d70a,0x3eb851ec,0x3ecccccd,0x3ee147ae,0x3ef5c28f,0x3f051eb8,
    0x3f1020c5,0x3f1b645a,0x3f26a7f0,0x3f31eb85,0x3f3ced91,0x3f483127,0x3f533333,
    0x3f5e76c9,0x3f69ba5e,0x3f74bc6a,0x3f800000)
MASTER_NORMALIZED=tuple(struct.unpack("<I",struct.pack("<f",index/24))[0] for index in range(25))

def build(path):
    subprocess.run(["bash",str(ROOT/"tools/build_phase10_interface.sh"),str(path)],check=True)
    symbols={parts[2]:int(parts[0],16)&~1 for row in subprocess.check_output(
        ["llvm-nm",str(path/"interface.elf")],text=True).splitlines()
        if len(parts:=row.split())==3}
    return (path/"interface.bin").read_bytes(),symbols

def invoke(uc,entry,mailbox,command,data,length):
    stop=0x1009fff0
    uc.reg_write(UC_ARM_REG_R0,mailbox);uc.reg_write(UC_ARM_REG_R1,command)
    uc.reg_write(UC_ARM_REG_R2,data);uc.reg_write(UC_ARM_REG_R3,length)
    uc.reg_write(UC_ARM_REG_SP,0x20008000);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(entry|1,stop,count=400000)
    return uc.reg_read(UC_ARM_REG_R0)

def machine(tmp_path):
    image,symbols=build(tmp_path/"build");uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0xa0000);uc.mem_map(0x20000000,0x10000);uc.mem_write(0x20002400,image)
    root,peer,descriptors,guitar,amp=0x10004368,0x315030,0x10006940,0x10004388,0x100044a8
    services=[0]*55;services[:5]=[0x200,root,descriptors,8,8]
    services[5:10]=[0x254,guitar,0x10006eb0,25,25]
    services[50:55]=[0x217,amp,0x10006c18,5,5]
    uc.mem_write(0x100162c4,struct.pack("<55I",*services));uc.mem_write(0x100041b0,struct.pack("<I",root))
    uc.mem_write(root,struct.pack("<4I",0,peer,0,0xffffffff))
    uc.mem_write(guitar,struct.pack("<4I",0,peer,root,0))
    uc.mem_write(amp,struct.pack("<8I",0,peer,guitar,7,77,0,0,0))
    keys=(0x25d,0x399,0x25f,0x260,0x39a,0x39b,0x261,0x262)
    tags=(3,1,2,3,1,1,1,3)
    maximums=(0x3f800000,0,1,0x3f800000,0,0,0,0x3f800000)
    uc.mem_write(descriptors,b"".join(struct.pack("<5I",key,tags[i],i+1,0,maximums[i]) for i,key in enumerate(keys)))
    mailbox,data,length=0x20006000,0x20006200,0x20006100
    uc.mem_write(mailbox,struct.pack("<8I",0x3142584d,1,9,0,0,0,0,0));uc.mem_write(length,struct.pack("<I",64))
    values=dict(zip(PROPERTIES,(0,0,0,1,1)))
    effects={prop:index&1 for index,prop in enumerate(EFFECTS)}
    tone_values={prop:(0x3f000000 if tag==3 else index&1)
        for index,(prop,tag) in enumerate(zip(TONE_PROPERTIES,TONE_TAGS))}
    tone_values.update(effects)
    captured={"delays":[],"master":24,"write_errors":[],"suppress_writes":0,"model_errors":[],"preset_errors":[],"bt_pages":[],
        "tone_values":tone_values,"tone_read_errors":[],"tone_write_errors":[],"tone_suppress_writes":0};calls=[]
    def hook(u,address,_size,_user):
        lr=u.reg_read(UC_ARM_REG_LR)
        if address==0x10087fc0:
            service=u.reg_read(UC_ARM_REG_R0);prop=u.reg_read(UC_ARM_REG_R1)
            if service==1 and captured["tone_read_errors"]:
                u.reg_write(UC_ARM_REG_R0,captured["tone_read_errors"].pop(0)&0xffffffff)
                u.reg_write(UC_ARM_REG_PC,lr);return
            tag=TONE_TAGS[TONE_PROPERTIES.index(prop)] if service==1 else (3 if prop==0x260 else (2 if prop==0x25f else 1))
            value=captured["tone_values"][prop] if service==1 else (MASTER_WORDS[captured["master"]] if prop==0x260 else values[prop])
            u.mem_write(u.reg_read(UC_ARM_REG_R2),struct.pack("<2I",tag,value));u.reg_write(UC_ARM_REG_R0,4)
        elif address==0x100879e8:
            descriptor=u.reg_read(UC_ARM_REG_R1);bits=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_R2),4))[0]
            index=(descriptor-descriptors)//20;prop=keys[index];value=1 if bits==0x3f800000 else 0
            calls.append((prop,value))
            if captured["write_errors"]:u.reg_write(UC_ARM_REG_R0,captured["write_errors"].pop(0)&0xffffffff)
            else:
                if captured["suppress_writes"]:captured["suppress_writes"]-=1
                else:values[prop]=value
                u.reg_write(UC_ARM_REG_R0,4)
        elif address==0x1008807e:
            value=u.reg_read(UC_ARM_REG_R0);values[0x25f]=value;calls.append((0x25f,value));u.reg_write(UC_ARM_REG_R0,4)
        elif address==0x10085fb0:
            record=u.reg_read(UC_ARM_REG_R3);tag,bits=struct.unpack("<2I",u.mem_read(record,8))
            service=u.reg_read(UC_ARM_REG_R0);prop=u.reg_read(UC_ARM_REG_R1)
            if service==0 and prop==0x260:
                assert tag==3 and bits in MASTER_NORMALIZED
                captured["master"]=MASTER_NORMALIZED.index(bits);calls.append(("master",captured["master"]))
            else:
                index=TONE_PROPERTIES.index(prop);assert service==1 and tag==TONE_TAGS[index]
                if captured["tone_write_errors"]:
                    u.reg_write(UC_ARM_REG_R0,captured["tone_write_errors"].pop(0)&0xffffffff)
                    u.reg_write(UC_ARM_REG_PC,lr);return
                if captured["tone_suppress_writes"]:captured["tone_suppress_writes"]-=1
                else:
                    captured["tone_values"][prop]=bits
                    if prop in effects:effects[prop]=bits
                calls.append(("tone",index,bits))
            u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x100864a4:
            value=u.reg_read(UC_ARM_REG_R0);calls.append(("preset",value))
            if captured["preset_errors"]:u.reg_write(UC_ARM_REG_R0,captured["preset_errors"].pop(0)&0xffffffff)
            else:u.mem_write(0x100054d4,struct.pack("<I",value));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10088028:
            prop=u.reg_read(UC_ARM_REG_R1);value=u.reg_read(UC_ARM_REG_R2)
            effects[prop]=value;captured["tone_values"][prop]=value;calls.append((prop,value));u.reg_write(UC_ARM_REG_R0,4)
        elif address==0x10081950:
            record=u.reg_read(UC_ARM_REG_R1);words=[0]*14;words[2]=0x55
            u.mem_write(record,struct.pack("<14I",*words));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10082dc2:
            symbol=u.reg_read(UC_ARM_REG_R1);ordinal=u.reg_read(UC_ARM_REG_R2);glob=u.reg_read(UC_ARM_REG_R3)
            pair=(57,77) if symbol==0x55 else (64,66)
            u.mem_write(ordinal,struct.pack("<I",pair[0]));u.mem_write(glob,struct.pack("<I",pair[1]));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10083058:
            ordinal=u.reg_read(UC_ARM_REG_R1);calls.append(("model",ordinal))
            if captured["model_errors"]:u.reg_write(UC_ARM_REG_R0,captured["model_errors"].pop(0)&0xffffffff)
            else:u.mem_write(amp+16,struct.pack("<I",66 if ordinal==64 else 77));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10009328:
            captured.update(entry=u.reg_read(UC_ARM_REG_R0),priority=u.reg_read(UC_ARM_REG_R1),
                stack=u.reg_read(UC_ARM_REG_R2),size=u.reg_read(UC_ARM_REG_R3),
                context=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_SP),4))[0]);u.reg_write(UC_ARM_REG_R0,13)
        elif address==0x1001684c:u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x100168ac:
            ticks=u.reg_read(UC_ARM_REG_R0);captured["delays"].append(ticks)
            if ticks==1:
                u.reg_write(UC_ARM_REG_PC,0x1009fff0);return
        elif address==0x1008733c:
            state=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_R0),4))[0]
            captured["bt_pages"].append(state);u.reg_write(UC_ARM_REG_R0,0)
        else:return
        u.reg_write(UC_ARM_REG_PC,lr)
    uc.hook_add(UC_HOOK_CODE,hook)
    return uc,symbols,mailbox,data,length,values,effects,captured,calls

def arm_queue_run(uc,s,mailbox,data,length,command,captured):
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x17f,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P10W" and struct.unpack("<2I",uc.mem_read(data+4,8))==(0,13)
    assert (captured["stack"],captured["size"])==(STACK_BASE,STACK_BYTES)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x180,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,command,data,length)==0
    stop=0x1009fff0;uc.reg_write(UC_ARM_REG_R0,captured["context"]);uc.reg_write(UC_ARM_REG_SP,STACK_BASE+STACK_BYTES-0x40)
    uc.reg_write(UC_ARM_REG_LR,stop|1);uc.emu_start(captured["entry"]|1,stop,count=500000)

def test_worker_stack_is_loader_owned_and_disjoint_from_usb_descriptors(tmp_path):
    image,_=build(tmp_path/"build")
    assert 0x20002400+len(image)<=STACK_BASE
    assert STACK_BASE+STACK_BYTES==0x20004000
    for start,end in (USB_PLAYBACK_DESCRIPTORS,USB_CAPTURE_DESCRIPTORS):
        assert STACK_BASE+STACK_BYTES<=start or STACK_BASE>=end

def test_output_and_guitar_journals_restore(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x191,captured) # Main L -> 1
    assert values[0x399]==1 and calls[-1]==(0x399,1)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,4,data,length)==7
    arm_queue_run(uc,s,mailbox,data,length,0x198,captured) # guitar -> 0
    assert values[0x25f]==0
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert values==dict(zip(PROPERTIES,(0,0,0,1,1)))
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d0,data,length)==0
    status=struct.unpack("<15I",uc.mem_read(data+4,60))
    assert status[9:12]==(0,0,0) and status[13]==0

def test_nonce_is_one_use(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x17f,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x180,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x191,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x193,data,length)==3

def test_first_mutation_cannot_create_worker_inside_ep0(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x180,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x191,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P10Q" and struct.unpack("<I",uc.mem_read(data+4,4))[0]==12
    assert "entry" not in captured and values[0x399]==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x17f,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P10W" and struct.unpack("<2I",uc.mem_read(data+4,8))==(0,13)
    first_entry=captured["entry"]
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x17f,data,length)==0
    assert captured["entry"]==first_entry and struct.unpack("<2I",uc.mem_read(data+4,8))==(0,13)

def test_bluetooth_page_uses_exact_stock_state_handler_without_journal(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x183,captured)
    assert captured["bt_pages"]==[1]
    state=status(uc,s,mailbox,data,length)
    assert state[8:14]==(0x183,0,0,0,0,0)

def test_clean_mode_persists_until_explicit_restore(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    originals=effects.copy()
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x181,captured)
    assert all(value==0 for value in effects.values()) and calls.count(("model",64))==1
    assert ("model",57) not in calls
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d0,data,length)==0
    assert struct.unpack("<15I",uc.mem_read(data+4,60))[14]==1
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,4,data,length)==7
    arm_queue_run(uc,s,mailbox,data,length,0x182,captured)
    assert effects==originals and calls[-1]==("model",57)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d0,data,length)==0
    assert struct.unpack("<15I",uc.mem_read(data+4,60))[14]==0

def test_master_index_journals_and_restores(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x1a0+12,captured)
    assert captured["master"]==12 and calls[-1]==("master",12)
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert captured["master"]==24 and calls[-1]==("master",24)

def test_preset_journals_and_restores(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x1e3,captured)
    assert struct.unpack("<I",uc.mem_read(0x100054d4,4))[0]==3 and calls[-1]==("preset",3)
    uc.mem_write(length,struct.pack("<I",16));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d2,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P10P" and struct.unpack("<3I",uc.mem_read(data+4,12))==(1,0,3)
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert struct.unpack("<I",uc.mem_read(0x100054d4,4))[0]==0 and calls[-1]==("preset",0)

def test_preset_failure_compensates_and_clears_journal(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["preset_errors"]=[-9]
    arm_queue_run(uc,s,mailbox,data,length,0x1e2,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==3 and state[11]&0x40==0
    assert struct.unpack("<I",uc.mem_read(0x100054d4,4))[0]==0 and calls[-1]==("preset",0)

def test_tone_float_boolean_and_enum_journal_and_restore(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    originals=captured["tone_values"].copy()
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x200+0*101+37,captured)
    assert captured["tone_values"][0x214]==struct.unpack("<I",struct.pack("<f",.37))[0]
    arm_queue_run(uc,s,mailbox,data,length,0x200+9*101+100,captured)
    assert captured["tone_values"][0x23c]==1
    arm_queue_run(uc,s,mailbox,data,length,0x200+20*101,captured)
    assert captured["tone_values"][0x248]==0
    uc.mem_write(length,struct.pack("<I",16));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d3,data,length)==0
    valid,changed,count=struct.unpack("<3I",uc.mem_read(data+4,12))
    assert bytes(uc.mem_read(data,4))==b"P10E" and valid==(1<<0)|(1<<9)|(1<<20) and changed==(1<<0)|(1<<9) and count==23
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert captured["tone_values"]==originals

def test_tone_rejects_noncanonical_boolean_without_journal(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x200+4*101+50,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==1 and not any(call[0]=="tone" for call in calls)

def test_tone_read_setter_and_readback_failures_compensate(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    original=captured["tone_values"][0x214]
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["tone_read_errors"]=[-9]
    arm_queue_run(uc,s,mailbox,data,length,0x200+25,captured)
    assert status(uc,s,mailbox,data,length)[9]==2 and captured["tone_values"][0x214]==original
    captured["tone_write_errors"]=[-9]
    arm_queue_run(uc,s,mailbox,data,length,0x200+25,captured)
    assert status(uc,s,mailbox,data,length)[9]==3 and captured["tone_values"][0x214]==original
    captured["tone_suppress_writes"]=1
    arm_queue_run(uc,s,mailbox,data,length,0x200+25,captured)
    assert status(uc,s,mailbox,data,length)[9]==4 and captured["tone_values"][0x214]==original

def test_failed_tone_compensation_retains_journal_and_blocks_clean(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["tone_write_errors"]=[-9,-8]
    arm_queue_run(uc,s,mailbox,data,length,0x200+25,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==5 and state[13]==1
    arm_queue_run(uc,s,mailbox,data,length,0x181,captured)
    assert status(uc,s,mailbox,data,length)[9]==1
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert status(uc,s,mailbox,data,length)[13]==0

def test_clean_mode_rejects_tone_until_restored(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    arm_queue_run(uc,s,mailbox,data,length,0x181,captured)
    arm_queue_run(uc,s,mailbox,data,length,0x200+25,captured)
    assert status(uc,s,mailbox,data,length)[9]==1
    arm_queue_run(uc,s,mailbox,data,length,0x182,captured)

def status(uc,s,mailbox,data,length):
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d0,data,length)==0
    return struct.unpack("<15I",uc.mem_read(data+4,60))

def journal_status(uc,s,mailbox,data,length):
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x1d1,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P10J"
    return struct.unpack("<15I",uc.mem_read(data+4,60))

def test_agent_compensates_setter_and_readback_failures(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["write_errors"]=[-9]
    arm_queue_run(uc,s,mailbox,data,length,0x191,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[1]==5 and state[9]==3 and state[11]==0 and values[0x399]==0
    captured["suppress_writes"]=1
    arm_queue_run(uc,s,mailbox,data,length,0x191,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==4 and state[11]==0 and values[0x399]==0

def test_failed_compensation_retains_journal_and_blocks_stop(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["write_errors"]=[-9,-8]
    arm_queue_run(uc,s,mailbox,data,length,0x191,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==5 and state[11]==1 and state[13]==1
    detail=journal_status(uc,s,mailbox,data,length)
    assert detail[5:7]==(0,0)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,4,data,length)==7
    arm_queue_run(uc,s,mailbox,data,length,0x1c0,captured)
    assert values[0x399]==0 and status(uc,s,mailbox,data,length)[11]==0

def test_clean_model_failure_compensates_every_journal(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    originals=effects.copy();assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    captured["model_errors"]=[-9]
    arm_queue_run(uc,s,mailbox,data,length,0x181,captured)
    state=status(uc,s,mailbox,data,length)
    assert state[9]==3 and state[13]==0 and state[14]==0 and effects==originals

def test_corrupt_topology_and_busy_epoch_fail_closed(tmp_path):
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path)
    uc.mem_write(0x10006940,struct.pack("<I",0xdeadbeef))
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==12
    uc,s,mailbox,data,length,values,effects,captured,calls=machine(tmp_path/"busy")
    assert invoke(uc,s["tt_phase10_interface"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x17f,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x180,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x191,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,0x180,data,length)==3
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase10_interface"],mailbox,4,data,length)==7

def test_build_is_deterministic_and_bounded(tmp_path):
    one,_=build(tmp_path/"one");two,_=build(tmp_path/"two")
    assert one==two and len(one)<=0x1c00
    assert "There are no relocations" in (tmp_path/"one"/"layout.txt").read_text()
