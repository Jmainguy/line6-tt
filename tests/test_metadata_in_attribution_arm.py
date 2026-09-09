"""Actual IN identity provider; exclusive lease provenance remains modeled."""
import struct
import subprocess
from pathlib import Path
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS,UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

ROOT=Path(__file__).resolve().parents[1]

@pytest.fixture(scope='module',params=[0x20003cac,0x20003eac])
def attribution(tmp_path_factory,request):
    folder=tmp_path_factory.mktemp('in-attribution')
    return build_attribution(folder,request.param)

@pytest.fixture(scope='module')
def attribution_legacy(tmp_path_factory):
    return build_attribution(tmp_path_factory.mktemp('in-attribution-route'),0x20003cac)

def build_attribution(folder,sub):
    symbols={'tt_probe_submissions':sub,'tt_metadata_takeover_state':0x2000d48c,
             'tt_metadata_observer_state':0x10017fd0,
             'tt_metadata_publication_state':0x20003ff8,'tt_stock_ep0_writers':0x2000d4cc}
    outputs=[]
    for name in ('first','second'):
        obj,elf,binary=[folder/(name+s) for s in ('.o','.elf','.bin')]
        subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb',
            '-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector',
            '-Wall','-Wextra','-Werror','-c',str(ROOT/'tests/metadata_in_attribution_arm.c'),
            '-o',str(obj)],check=True)
        subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/metadata-in-attribution.ld'),
            *['--defsym='+k+'='+hex(v) for k,v in symbols.items()],str(obj),'-o',str(elf)],check=True)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)],text=True).strip()
        subprocess.run(['llvm-objcopy','--dump-section','.text='+str(binary),str(elf)],check=True)
        outputs.append(binary.read_bytes())
    assert outputs[0]==outputs[1]
    return outputs[0],sub

@pytest.mark.parametrize('original',[0,0x18008,0xffffffff])
@pytest.mark.parametrize('fault',[None,'mask','privilege','writer','lease','lease_epoch',
    'sub_failed','slot_idle','slot_done','serial','epoch','publication','armed',
    'observer_serial','observer_epoch','timeout','timeout_range','cancel','dtd','qh','alias'])
def test_in_attribution_identity(attribution,original,fault):
    code,sub=attribution
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),
                (0x2000d000,0x1000),(0x1402e000,0x1000)):
        uc.mem_map(a,n)
    uc.mem_write(0x1402e400,code)
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    put(sub,0,0,0,7,9,2,7,0)
    put(0x2000d48c,4,9)
    put(0x10017fd0,7,9,100,10,2,1)
    put(0x20003ff8,9,0)
    put(0x10005b0c,0x2000d000,0x2000c800)
    changes={'writer':(0x2000d4cc,1),'lease':(0x2000d48c,2),
        'lease_epoch':(0x2000d490,8),'sub_failed':(sub+28,1),
        'slot_idle':(sub+20,0),'slot_done':(sub+20,3),'serial':(sub+12,0),
        'epoch':(sub+16,1),'publication':(0x20003ff8,8),'armed':(0x20003ffc,1),
        'observer_serial':(0x10017fd0,6),'observer_epoch':(0x10017fd4,8),
        'timeout':(0x10017fdc,0),'timeout_range':(0x10017fdc,0x80000000),
        'cancel':(0x10017fe4,3),'dtd':(0x10005b0c,0x2000d020),
        'qh':(0x10005b10,0x2000c840)}
    if fault in changes:put(*changes[fault])
    output,sp,stop=0x10006000,0x10007000,0x10001020
    put(output,0xaaaaaaaa,0xbbbbbbbb)
    before=bytes(uc.mem_read(0x20000000,0x4000))+bytes(uc.mem_read(0x2000d000,0x1000))
    writes=[]
    def write(m,access,a,n,v,u):
        assert sp-128<=a and a+n<=sp or output<=a and a+n<=output+8
        if output<=a<output+8:
            assert m.reg_read(UC_ARM_REG_PRIMASK)==1
            writes.append((a,v))
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    # Unprivileged MRS PRIMASK reads zero architecturally.
    mask=int(fault not in ('mask','privilege'))
    for r,v in ((UC_ARM_REG_R0,original),(UC_ARM_REG_R1,output),
                (UC_ARM_REG_R2,output if fault=='alias' else output+4),
                (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1),
                (UC_ARM_REG_PRIMASK,mask),(UC_ARM_REG_CONTROL,int(fault=='privilege'))):
        uc.reg_write(r,v)
    uc.emu_start(0x1402e401,stop,count=1000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop
    assert uc.reg_read(UC_ARM_REG_SP)==sp and uc.reg_read(UC_ARM_REG_PRIMASK)==mask
    assert uc.reg_read(UC_ARM_REG_R0)==int(fault is None)
    assert writes==([(output,7),(output+4,9)] if fault is None else [])
    assert before==bytes(uc.mem_read(0x20000000,0x4000))+bytes(uc.mem_read(0x2000d000,0x1000))
