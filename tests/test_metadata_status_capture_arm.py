"""ARM capture then stock dTD mutation in one state; no installed hook.

The test driver explicitly supplies independently attributed identity and
invokes the two stages. It does not prove a production bridge or attribution.
"""
import struct
import subprocess
import sys
from pathlib import Path
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_IPSR, UC_ARM_REG_CONTROL

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes

@pytest.fixture(scope='module')
def code(tmp_path_factory):
    directory=tmp_path_factory.mktemp('status-capture-arm')
    outputs=[]
    for name in ('one','two'):
        obj,elf,binary=[directory/(name+suffix) for suffix in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-unaligned-access',
            '-fstack-usage','-Wall','-Wextra','-Werror','-c',
            str(ROOT/'tests/metadata_status_capture_arm_probe.c'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',
            str(ROOT/'tests/metadata-status-capture-probe.ld'),str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0]==outputs[1]
    print('status capture bytes:',len(outputs[0]))
    return outputs[0]

@pytest.mark.parametrize('token',[0,0x8000,0x8080,0x8040,0x8020,0x8008,0x18000])
@pytest.mark.parametrize('fault',[None,'unmasked','privilege','proof','truthy','serial','epoch','done','occupied'])
def test_capture_then_mutation(code,token,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000d000,0x1000),(0x1402f000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x1402f000,code)
    raw=stock_bytes()
    uc.mem_write(0x10012100,raw(0x10012100,0x16))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a,n):return struct.unpack('<'+'I'*n,uc.mem_read(a,4*n))
    ctx,table,sub,record=0x100059c4,0x10006000,0x20003cac,0x2000d480
    put(sub,0,0,0,1,9,3 if fault=='done' else 2,1,0)
    put(ctx+0x148,0x2000d000);put(table+0xb0,ctx);put(0x2000d024,token)
    if fault=='occupied':put(record,7,8,0x8000)
    before=get(record,3);sub_before=get(sub,8)
    stack,stop=0x10007000,0x10001000
    mask=int(fault!='unmasked')
    uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.reg_write(UC_ARM_REG_CONTROL,int(fault=='privilege'))
    uc.reg_write(UC_ARM_REG_IPSR,0 if fault=='privilege' else 16)
    writes=[]
    def write(m,access,a,n,value,user):
        assert stack-64<=a<stack or record<=a and a+n<=record+12 or a==0x2000d024
        if record<=a<record+12:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            writes.append(a)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    def capture():
        for r,v in ((UC_ARM_REG_R0,token),(UC_ARM_REG_R1,2 if fault=='serial' else 1),
            (UC_ARM_REG_R2,10 if fault=='epoch' else 9),
            (UC_ARM_REG_R3,0 if fault=='proof' else 2 if fault=='truthy' else 1),
            (UC_ARM_REG_SP,stack),(UC_ARM_REG_LR,stop|1)):
            uc.reg_write(r,v)
        uc.emu_start(0x1402f001,stop,count=500)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==stack
        # Unicorn's special-register read in unprivileged thread mode exposes
        # zero, not the privileged mask value. That case proves rejection,
        # not preservation of a privileged register through its API view.
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==(0 if fault=='privilege' else mask)
        return uc.reg_read(UC_ARM_REG_R0)
    assert capture()==int(fault is None)
    captured=get(record,3)
    assert captured==((1,9,token) if fault is None else before)
    assert bool(writes)==(fault is None)
    assert get(sub,8)==sub_before
    assert not capture()  # replay cannot overwrite either accepted or occupied record
    uc.reg_write(UC_ARM_REG_R1,0x2000d000)
    uc.reg_write(UC_ARM_REG_R2,table)
    uc.reg_write(UC_ARM_REG_R3,token)
    uc.emu_start(0x10012101,0x10012116,count=30)
    assert uc.reg_read(UC_ARM_REG_PC)==0x10012116
    assert get(0x2000d024,1)==(token|0xc0,)
    assert get(record,3)==captured
