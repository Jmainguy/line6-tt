"""Execute stock streamed-frame control flow with modeled leaf I/O only.

No controller or scheduler model; establishes frame lifetime across chunks
and failure exits for the future whole-frame admission wrapper.
"""
import struct
import sys
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def wrapper(tmp_path_factory):
    directory=tmp_path_factory.mktemp('streamed-real-wrapper')
    objects=[]
    for source in ('frame_hook_abi_probe.S','frame_hook_trampoline_probe.S','frame_hook_helpers_probe.c'):
        obj=directory/(source+'.o')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
                        '-Oz','-ffreestanding','-fno-builtin','-DTT_REAL_ADMISSION_HELPERS',
                        '-I',str(ROOT/'firmware'),'-c',str(ROOT/'tests'/source),'-o',str(obj)],check=True)
        objects.append(str(obj))
    elf=directory/'wrapper.elf'
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/frame_hook_trampoline_probe.ld'),
                    *objects,'-o',str(elf)],check=True)
    assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)])
    sections={}
    for name,address in (('fixed_patch',0x100824cc),('streamed_patch',0x100824fa),
                         ('notification_patch',0x1008257a),('probe',0x10089930),('frame_state',0x200022e4)):
        path=directory/(name+'.bin')
        subprocess.run(['llvm-objcopy','--dump-section',f'.{name}={path}',str(elf)],check=True)
        sections[address]=path.read_bytes()
    return sections


@pytest.mark.parametrize('failure,expected',[(None,16),('header',-7),('read',-8),
                                          ('short-read',-24),('write',-9),('short-write',-25)])
@pytest.mark.parametrize('wrapped',[False,True])
@pytest.mark.parametrize('initial_mask',[0,1])
def test_frame_spans_all_chunks_and_uses_common_exit(failure,expected,wrapped,initial_mask,wrapper):
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    uc.mem_map(0x10000000,0x20000)
    uc.mem_map(0x10080000,0xa000)
    uc.mem_map(0x20000000,0x4000)
    uc.mem_write(0x100824fa,raw(0x100824fa,0x80))
    ctx,stream,source,prefix,sp,stop=0x10002000,0x10003000,0x10004000,0x10004500,0x10006000,0x10001000
    if wrapped:
        ctx=0x10003f70
        for address,data in wrapper.items():
            uc.mem_write(address,data)
    stock_sp=sp-40 if wrapped else sp
    uc.reg_write(UC_ARM_REG_PRIMASK,initial_mask)
    uc.mem_write(ctx+4,struct.pack('<I',stream))
    uc.mem_write(sp,struct.pack('<III',8,source,272))
    events=[]
    def code(machine,address,size,user):
        if address not in (0x10082492,0x1008249a,0x10082470,0x10082488):
            return
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==initial_mask
        if wrapped:
            assert bytes(machine.mem_read(0x200022e4,12))==struct.pack('<III',1,0,0)
        r0,r1,r2,r3=[machine.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        if address==0x10082492:
            assert r0==stream
            events.append(('ready',))
            result=1
        elif address==0x1008249a:
            assert (r0,r1,r2,r3)==(ctx+4,0x1234,2,prefix)
            assert struct.unpack('<II',machine.mem_read(machine.reg_read(UC_ARM_REG_SP),8))==(8,272)
            events.append(('header',))
            result=-7 if failure=='header' else 0
        elif address==0x10082470:
            assert r0==source and stock_sp-168<=r1 and r1+r2<=stock_sp
            events.append(('read',r2))
            machine.mem_write(r1,b'\x5a'*r2)
            result=-8 if failure=='read' else r2-1 if failure=='short-read' else r2
        else:
            assert r0==stream and bytes(machine.mem_read(r1,r2))==b'\x5a'*r2
            events.append(('write',r2))
            result=-9 if failure=='write' else r2-1 if failure=='short-write' else r2
        machine.reg_write(UC_ARM_REG_R0,result&0xffffffff)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        if wrapped and 0x200022e4<=address and address+size<=0x200022f0:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        else:
            assert stock_sp-168<=address and address+size<=sp
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    for reg,value in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,0x1234),(UC_ARM_REG_R2,2),
                      (UC_ARM_REG_R3,prefix),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(reg,value)
    uc.emu_start(0x100824fb,stop,count=3000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==initial_mask
    if wrapped:
        assert bytes(uc.mem_read(0x200022e4,12))==struct.pack('<III',0,0,int(expected<0))
    assert uc.reg_read(UC_ARM_REG_R0)==expected&0xffffffff
    tail=[] if failure=='header' else [('read',128)]
    if failure in ('write','short-write'):
        tail.append(('write',128))
    if failure is None:
        tail=[('read',128),('write',128),('read',128),('write',128),('read',16),('write',16)]
    assert events==[('ready',),('header',)]+tail


@pytest.mark.parametrize('kind',['fixed','notification'])
@pytest.mark.parametrize('failure',[None,'not-ready','header','write'])
@pytest.mark.parametrize('initial_mask',[0,1])
def test_other_real_senders_preserve_whole_frame_guard(wrapper,kind,failure,initial_mask):
    if kind=='fixed' and failure=='write':
        pytest.skip('fixed payload is sent inside the modeled header helper')
    raw=stock_bytes()
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for address,size in ((0x10000000,0x20000),(0x10080000,0xa000),(0x20000000,0x4000)):
        uc.mem_map(address,size)
    entry,end=(0x100824cc,0x100824fa) if kind=='fixed' else (0x1008257a,0x100825c6)
    uc.mem_write(entry,raw(entry,end-entry))
    for address,data in wrapper.items():
        uc.mem_write(address,data)
    ctx,stream,prefix,body,sp,stop=0x10003f70,0x10003000,0x10004500,0x10004600,0x10006000,0x10001000
    uc.mem_write(ctx+4,struct.pack('<I',stream))
    uc.mem_write(body,b'\x5a'*16)
    uc.mem_write(sp,struct.pack('<II',8,0) if kind=='fixed' else struct.pack('<II',body,16))
    uc.reg_write(UC_ARM_REG_PRIMASK,initial_mask)
    events=[]
    def code(machine,address,size,user):
        if address not in (0x10082492,0x1008249a,0x10082488):
            return
        assert bytes(machine.mem_read(0x200022e4,12))==struct.pack('<III',1,0,0)
        assert machine.reg_read(UC_ARM_REG_PRIMASK)==initial_mask
        r0,r1,r2,r3=[machine.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
        if address==0x10082492:
            assert r0==stream
            events.append('ready')
            result=0 if failure=='not-ready' else 1
        elif address==0x1008249a:
            assert (r0,r1,r2,r3)==(ctx+4,0x1234 if kind=='fixed' else 0xffffffff,8,prefix)
            assert struct.unpack('<II',machine.mem_read(machine.reg_read(UC_ARM_REG_SP),8))==(8,0 if kind=='fixed' else 16)
            events.append('header')
            result=-7 if failure=='header' else 8
        else:
            assert kind=='notification' and (r0,r1,r2)==(stream,body,16)
            events.append('write')
            result=-9 if failure=='write' else 16
        machine.reg_write(UC_ARM_REG_R0,result&0xffffffff)
        machine.reg_write(UC_ARM_REG_PC,machine.reg_read(UC_ARM_REG_LR))
    def write(machine,access,address,size,value,user):
        if 0x200022e4<=address and address+size<=0x200022f0:
            assert machine.reg_read(UC_ARM_REG_PRIMASK)==1
        else:
            assert sp-80<=address and address+size<=sp
    uc.hook_add(UC_HOOK_CODE,code)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    args=(ctx,0x1234,8,prefix) if kind=='fixed' else (ctx,8,prefix,8)
    for reg,value in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args):
        uc.reg_write(reg,value)
    uc.reg_write(UC_ARM_REG_SP,sp)
    uc.reg_write(UC_ARM_REG_LR,stop|1)
    uc.emu_start(entry|1,stop,count=3000)
    expected={'not-ready':-4,'header':-7,'write':-9}.get(failure,8 if kind=='fixed' else 16)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_R0)==expected&0xffffffff
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==initial_mask
    assert bytes(uc.mem_read(0x200022e4,12))==struct.pack('<III',0,0,int(expected<0))
    assert events==(['ready'] if failure=='not-ready' else ['ready','header']+
                    (['write'] if kind=='notification' and failure!='header' else []))
