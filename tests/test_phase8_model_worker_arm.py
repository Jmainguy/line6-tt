import struct
import subprocess
from pathlib import Path
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP)

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from test_reader_stock_mask import stock_bytes

def build(path):
    subprocess.run(["bash",str(ROOT/"tools/build_phase8_model_worker.sh"),str(path)],check=True)
    symbols={p[2]:int(p[0],16)&~1 for row in subprocess.check_output(
        ["llvm-nm",str(path/"worker.elf")],text=True).splitlines()
        if len(p:=row.split())==3}
    return (path/"worker.bin").read_bytes(),symbols

def invoke(uc,entry,mailbox,command,data,length):
    stop=0x1009fff0
    uc.reg_write(UC_ARM_REG_R0,mailbox);uc.reg_write(UC_ARM_REG_R1,command)
    uc.reg_write(UC_ARM_REG_R2,data);uc.reg_write(UC_ARM_REG_R3,length)
    uc.reg_write(UC_ARM_REG_SP,0x20008000);uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(entry|1,stop,count=300000)
    return uc.reg_read(UC_ARM_REG_R0)

def machine(tmp_path):
    image,symbols=build(tmp_path/"build")
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0xa0000);uc.mem_map(0x20000000,0x10000)
    uc.mem_write(0x20002400,image)
    root,guitar,amp=0x10004368,0x10004388,0x100044a8
    services=[0]*55;services[1]=root;services[6]=guitar
    services[50:55]=[0x217,amp,0x10006c18,5,5]
    uc.mem_write(0x100162c4,struct.pack("<55I",*services))
    uc.mem_write(0x100041b0,struct.pack("<I",root))
    uc.mem_write(amp,struct.pack("<8I",0,0x00315030,guitar,7,59,0,0,0x100044c8))
    mailbox,data,length=0x20006000,0x20006200,0x20006100
    uc.mem_write(mailbox,struct.pack("<8I",0x3142584d,1,67,0,0,0,0,0))
    uc.mem_write(length,struct.pack("<I",64))
    captured={};selects=[];task_starts=[]
    def hook(u,address,_size,_user):
        lr=u.reg_read(UC_ARM_REG_LR)
        if address==0x10081950:
            record=u.reg_read(UC_ARM_REG_R1)
            words=[0]*14;words[2]=0x55;words[3]=59;words[13]=60
            u.mem_write(record,struct.pack("<14I",*words));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10082dc2:
            symbol=u.reg_read(UC_ARM_REG_R1);ordinal=u.reg_read(UC_ARM_REG_R2);glob=u.reg_read(UC_ARM_REG_R3)
            value=(57,59) if symbol==0x55 else (64,66)
            u.mem_write(ordinal,struct.pack("<I",value[0]));u.mem_write(glob,struct.pack("<I",value[1]));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10009328:
            captured.update(entry=u.reg_read(UC_ARM_REG_R0),priority=u.reg_read(UC_ARM_REG_R1),
                stack=u.reg_read(UC_ARM_REG_R2),size=u.reg_read(UC_ARM_REG_R3),
                context=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_SP),4))[0])
            u.reg_write(UC_ARM_REG_R0,13)
        elif address==0x1001684c:
            task_starts.append(u.reg_read(UC_ARM_REG_R0));u.reg_write(UC_ARM_REG_R0,0)
        elif address==0x10083058:
            ordinal=u.reg_read(UC_ARM_REG_R1);selects.append(ordinal)
            u.mem_write(amp+16,struct.pack("<I",66 if ordinal==64 else 59));u.reg_write(UC_ARM_REG_R0,0)
        else:return
        u.reg_write(UC_ARM_REG_PC,lr)
    uc.hook_add(UC_HOOK_CODE,hook)
    return uc,symbols,mailbox,data,length,captured,selects,amp,task_starts

def test_worker_uses_stock_task_and_restores_model(tmp_path):
    uc,s,mailbox,data,length,captured,selects,amp,task_starts=machine(tmp_path)
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64))
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x150,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"MWA1"
    uc.mem_write(length,struct.pack("<I",64))
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x151,data,length)==0
    assert bytes(uc.mem_read(data,8))==b"MWQ1"+bytes(4)
    assert captured==dict(entry=s["model_worker"]|1,priority=0x51,
        stack=0x2000d480,size=0x380,context=s["runtime"])
    assert task_starts==[13]
    stop=0x100092b0
    uc.reg_write(UC_ARM_REG_R0,captured["context"]);uc.reg_write(UC_ARM_REG_SP,0x2000d7c0)
    uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(captured["entry"],stop,count=300000)
    assert selects==[64,57]
    assert struct.unpack("<I",uc.mem_read(amp+16,4))[0]==59
    uc.mem_write(length,struct.pack("<I",64))
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x152,data,length)==0
    values=struct.unpack("<15I",uc.mem_read(data+4,60))
    assert values[0:11]==(67,4,13,amp,0x00315030,59,57,64,66,66,59)
    assert values[11:]==(0,0,0,0)
    task=0x10007748+13*0x2c
    record=[0x2000d7c0,0x2000d800,0,13,4,0x51,0x51,s["model_worker"]|1,0,0,0]
    uc.mem_write(task,struct.pack("<11I",*record))
    uc.mem_write(length,struct.pack("<I",64))
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x153,data,length)==0
    assert bytes(uc.mem_read(data,4))==b"P8T2"
    assert struct.unpack("<6I",uc.mem_read(data+4,24))==(13,0x2000d7c0,
        0x2000d800,4,s["model_worker"]|1,0)
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,4,data,length)==0

def test_stop_refuses_queued_worker(tmp_path):
    uc,s,mailbox,data,length,_captured,_selects,_amp,_task_starts=machine(tmp_path)
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x150,data,length)==0
    uc.mem_write(length,struct.pack("<I",64));assert invoke(uc,s["tt_phase8_model_worker"],mailbox,0x151,data,length)==0
    assert invoke(uc,s["tt_phase8_model_worker"],mailbox,4,data,length)==7

def test_build_is_deterministic_and_task_return_is_stock_cleanup(tmp_path):
    one,s=build(tmp_path/"one");two,_=build(tmp_path/"two");assert one==two
    stock=stock_bytes()
    assert stock(0x100093a0,4)==struct.pack("<I",0x100092b1)
    cleanup=stock(0x100092b0,0x48)
    assert cleanup[:4]==bytes.fromhex("70b50df0")
    assert bytes.fromhex("23f0020343f00403") in cleanup
    # The stock list builder compares candidate priority (+0x18) against the
    # current node and inserts the candidate first only when it is greater.
    # This pins the direction behind worker 0x51 > USB EP0 0x50.
    assert stock(0x1001677e,10)==bytes.fromhex("986994690021844217d9")
    # Stock task-start entry, used by every recovered constructor caller.
    assert stock(0x1001684c,4)==bytes.fromhex("10b50446")
    reloc=subprocess.check_output(["llvm-readelf","-r",str(tmp_path/"one"/"worker.elf")],text=True)
    assert "There are no relocations in this file" in reloc
