"""Real stock continuation with explicit dispatcher/containment spies."""
import struct,subprocess,sys
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stock_mask import stock_bytes
@pytest.fixture(scope='module')
def route(tmp_path_factory):
    folder=tmp_path_factory.mktemp('out-irq-route');outputs=[]
    for name in ('a','b'):
        obj,elf=folder/(name+'.o'),folder/(name+'.elf')
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb','-c',str(ROOT/'tests/metadata_out_irq_route.S'),'-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-out-irq-route.ld'),str(obj),'-o',str(elf)],check=True)
        chunks={}
        for section,a in [('out_irq_patch',0x100120d4),('out_irq_veneer',0x10001040),('out_irq_route',0x1402d100)]:
            binary=folder/(name+section+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section','.'+section+'='+str(binary),str(elf)],check=True)
            chunks[a]=binary.read_bytes()
        outputs.append(chunks)
    assert outputs[0]==outputs[1];return outputs[0]
@pytest.mark.parametrize('decision',[0,1,2,0xffffffff])
@pytest.mark.parametrize('mask',[0,1])
@pytest.mark.parametrize('skew',[0,4])
def test_route(route,decision,mask,skew):
    raw=stock_bytes();uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x1402d000,0x1000),(0x2000d000,0x1000),(0x40006000,0x1000)):uc.mem_map(a,n)
    assert raw(0x100120d4,4)==bytes.fromhex('8b4a136c')
    uc.mem_write(0x100120b8,raw(0x100120b8,0x76));uc.mem_write(0x10012300,raw(0x10012300,8))
    for a,b in route.items():uc.mem_write(a,b)
    controller,table=struct.unpack('<II',raw(0x10012300,8))
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(table+0x40,0x10001101,0x10001121);put(table+0xb0,0x100059c4)
    put(0x100059c4+0x148,0x2000d000);put(0x2000d024,0x8000)
    put(controller+0x1bc,0x10001);sp=0x10007000+skew;trace=[]
    def code(m,a,n,u):
        if a in (0x10001020,0x10001060,0x10001100,0x10001120):
            if a in (0x10001020,0x10001060):
                assert m.reg_read(UC_ARM_REG_PRIMASK)==1 and m.reg_read(UC_ARM_REG_SP)%8==0
            trace.append(a);m.reg_write(UC_ARM_REG_R0,decision if a==0x10001020 else 1)
            m.reg_write(UC_ARM_REG_PC,m.reg_read(UC_ARM_REG_LR))
    def write(m,access,a,n,v,u):
        if a==controller+0x1bc:trace.append(('ack',v))
    uc.hook_add(UC_HOOK_CODE,code);uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.reg_write(UC_ARM_REG_SP,sp);uc.reg_write(UC_ARM_REG_PRIMASK,mask)
    uc.emu_start(0x100120b9,0x1001212e,count=3000)
    assert uc.reg_read(UC_ARM_REG_PC)==0x1001212e and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    expected=[0x10001020]
    if decision==0:expected += [0x10001100,('ack',1)]
    elif decision!=1:expected += [0x10001060]
    expected += [0x10001120,('ack',0x10000)]
    assert trace==expected
