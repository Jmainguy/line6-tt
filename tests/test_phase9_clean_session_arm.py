import hashlib
import struct
import subprocess
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

ROOT=Path(__file__).resolve().parents[1]
PROPERTIES=(0x240,0x23f,0x23e,0x23d,0x23c,0x241,0x242,0x243,0x245,0x246)

def build(path):
    subprocess.run(["bash",str(ROOT/"tools/build_phase9_clean_session.sh"),str(path)],check=True)
    symbols={p[2]:int(p[0],16)&~1 for row in subprocess.check_output(
        ["llvm-nm",str(path/"clean.elf")],text=True).splitlines() if len(p:=row.split())==3}
    return (path/"clean.bin").read_bytes(),symbols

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
    root,guitar,amp=0x10004368,0x10004388,0x100044a8
    services=[0]*55;services[1]=root;services[5:10]=[0x254,guitar,0x10006eb0,25,25]
    services[50:55]=[0x217,amp,0x10006c18,5,5];uc.mem_write(0x100162c4,struct.pack("<55I",*services))
    uc.mem_write(0x100041b0,struct.pack("<I",root));uc.mem_write(guitar,struct.pack("<4I",0,0x315030,root,0))
    uc.mem_write(amp,struct.pack("<8I",0,0x315030,guitar,7,77,0,0,0x100044c8))
    mailbox,data,length=0x20006000,0x20006200,0x20006100
    uc.mem_write(mailbox,struct.pack("<8I",0x3142584d,1,1,0,0,0,0,0));uc.mem_write(length,struct.pack("<I",64))
    values={p:(i&1) for i,p in enumerate(PROPERTIES)};calls=[];captured={"delays":[]}
    def hook(u,address,_size,_user):
        lr=u.reg_read(UC_ARM_REG_LR)
        if address==0x10081950:
            record=u.reg_read(UC_ARM_REG_R1);words=[0]*14;words[2]=0x55
            u.mem_write(record,struct.pack("<14I",*words));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10082dc2:
            symbol=u.reg_read(UC_ARM_REG_R1);ordinal=u.reg_read(UC_ARM_REG_R2);glob=u.reg_read(UC_ARM_REG_R3)
            pair=(57,77) if symbol==0x55 else (64,66);u.mem_write(ordinal,struct.pack("<I",pair[0]));u.mem_write(glob,struct.pack("<I",pair[1]));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10087fc0:
            prop=u.reg_read(UC_ARM_REG_R1);u.mem_write(u.reg_read(UC_ARM_REG_R2),struct.pack("<2I",1,values[prop]));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10088028:
            prop=u.reg_read(UC_ARM_REG_R1);value=u.reg_read(UC_ARM_REG_R2);values[prop]=value;calls.append((prop,value));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10083058:
            ordinal=u.reg_read(UC_ARM_REG_R1);u.mem_write(amp+16,struct.pack("<I",66 if ordinal==64 else 77));calls.append(("model",ordinal));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10009328:
            captured.update(entry=u.reg_read(UC_ARM_REG_R0),priority=u.reg_read(UC_ARM_REG_R1),stack=u.reg_read(UC_ARM_REG_R2),size=u.reg_read(UC_ARM_REG_R3),context=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_SP),4))[0]);u.reg_write(UC_ARM_REG_R0,13)
        elif address==0x1001684c:
            captured["started"]=u.reg_read(UC_ARM_REG_R0);u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x100168ac:
            ticks=u.reg_read(UC_ARM_REG_R0);captured["delays"].append(ticks)
            if ticks==1 and captured.get("context"):
                phase=struct.unpack("<I",u.mem_read(captured["context"]+8,4))[0]
                if phase in (6,7):
                    captured["completed_runs"]=captured.get("completed_runs",0)+1
                    if captured.get("repeat") and captured["completed_runs"]==1:
                        runtime=captured["context"]
                        u.mem_write(runtime+20,b"\0"*28)
                        u.mem_write(runtime+52,b"\0"*12)
                        u.mem_write(runtime+8,struct.pack("<I",2))
                        u.mem_write(runtime+64,struct.pack("<I",2))
                    else:u.mem_write(captured["context"]+72,struct.pack("<I",1))
        else:return
        u.reg_write(UC_ARM_REG_PC,lr)
    uc.hook_add(UC_HOOK_CODE,hook)
    return uc,symbols,mailbox,data,length,values,calls,captured,amp

def test_clean_session_disables_holds_and_restores(tmp_path):
    uc,s,mailbox,data,length,values,calls,captured,amp=machine(tmp_path)
    assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x170,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x171,data,length)==0
    assert captured==dict(delays=[],entry=s["clean_worker"]|1,priority=0x4a,stack=0x2000d200,size=0x600,context=s["runtime"],started=13)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,4,data,length)==7
    stop=0x100092b0;uc.reg_write(UC_ARM_REG_R0,captured["context"]);uc.reg_write(UC_ARM_REG_SP,0x2000d7c0);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(captured["entry"],stop,count=600000)
    assert captured["delays"]==[64]*10+[10000000]+[64]*10+[1]
    assert values=={p:(i&1) for i,p in enumerate(PROPERTIES)}
    assert calls[0]==("model",64) and calls[-1]==("model",57)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x172,data,length)==0
    status=struct.unpack("<15I",uc.mem_read(data+4,60))
    assert status[1]==8 and status[6:8]==(66,77) and status[9:11]==(0x3ff,0x3ff)
    assert status[11:]==(0,0,0,0)
    uc.mem_write(0x10007748+13*44+16,struct.pack("<I",5))
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x174,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"C9T1" and struct.unpack("<2I",uc.mem_read(data+4,8))==(13,1)
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,4,data,length)==0

def test_persistent_worker_runs_two_sessions_before_retirement(tmp_path):
    uc,s,mailbox,data,length,values,calls,captured,amp=machine(tmp_path)
    assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x170,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase9_clean_session"],mailbox,0x171,data,length)==0
    captured["repeat"]=True
    stop=0x100092b0;uc.reg_write(UC_ARM_REG_R0,captured["context"]);uc.reg_write(UC_ARM_REG_SP,0x2000d7c0);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(captured["entry"],stop,count=1200000)
    assert captured["completed_runs"]==2
    assert calls.count(("model",64))==2 and calls.count(("model",57))==2
    runtime=struct.unpack("<19I",uc.mem_read(captured["context"],76))
    assert runtime[2]==8 and runtime[16:18]==(2,2)
    assert values=={p:(i&1) for i,p in enumerate(PROPERTIES)}

def test_clean_session_build_is_deterministic_and_bounded(tmp_path):
    one,_=build(tmp_path/"one");two,_=build(tmp_path/"two")
    assert one==two and len(one)<=0x1c00
    assert hashlib.sha256(one).digest()==hashlib.sha256(two).digest()
    layout=(tmp_path/"one"/"layout.txt").read_text()
    assert "There are no relocations" in layout
