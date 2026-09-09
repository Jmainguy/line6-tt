"""Linked reserve/flush/drain -> transmitter, with hardware transitions modeled."""
import struct
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import *

def execute_handoff(directory,fault):
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
    for a,n in ((0x10000000,0x20000),(0x20000000,0x4000),(0x2000c000,0x2000),
                (0x1402d000,0x3000),(0x40006000,0x1000)):uc.mem_map(a,n)
    for a,name in ((0x1402d400,'metadata-transmit'),(0x1402da00,'metadata-task-account'),
        (0x1402dc00,'metadata-task-start'),(0x1402dd00,'metadata-io'),
        (0x1402f300,'lifecycle-takeover_adapter'),(0x1402f900,'lifecycle-takeover_handoff')):
        uc.mem_write(a,(directory/(name+'.bin')).read_bytes())
    def put(a,*v):uc.mem_write(a,struct.pack('<'+'I'*len(v),*v))
    def get(a):return struct.unpack('<I',uc.mem_read(a,4))[0]
    ctx,sp,stop,state=0x100059c4,0x10004e20,0x10001020,0x2000d48c
    put(0x10007744,3);put(0x10004b5c,3);put(0x10000008,100)
    put(0x10004b68,1);put(0x10004b58,3 if fault=='mailbox' else 1)
    put(0x200023e8,9,9,0x002a69c0,20<<16)
    put(0x20003ff8,9,0 if fault=='publication' else 1)
    put(ctx+0x128,0x002a69c0,20<<16)
    uc.mem_write(ctx+0x120,struct.pack('<IH',0x10005a2e,20))
    put(ctx+0x148,0x2000d000,0x2000c800)
    put(0x2000384c+96,1,9,1,1,0,0,0)
    put(0x400061bc,0x90009)
    writes=[];pending=[];low=[sp]
    def write(m,kind,a,n,v,user):
        if sp-512<=a and a+n<=sp:low[0]=min(low[0],a);return
        assert m.reg_read(UC_ARM_REG_PRIMASK)==1
        if a>=0x40006000:
            assert a in (0x400061bc,0x400061b0,0x400061b4)
            writes.append((a,v))
            if a==0x400061bc:pending.append((a,get(a)&~v))
            elif a==0x400061b0:
                assert v==0x10000
                pending.extend([(a,0),(0x400061b8,0x10000)])
        else:
            assert any(base<=a and a+n<=base+size for base,size in (
                (state,64),(0x2000d4d0,4),(0x2000d020,32),(0x2000c848,8),
                (ctx+0x120,6),(0x20003ff8,8),(0x20003cac,32),(0x10017fd0,24)))
    def instruction(m,a,n,user):
        while pending:
            address,value=pending.pop(0);put(address,value)
        if a==0x1402dc00:assert get(state)==4 and m.reg_read(UC_ARM_REG_PRIMASK)==1
    uc.hook_add(UC_HOOK_MEM_WRITE,write);uc.hook_add(UC_HOOK_CODE,instruction)
    def takeover(action):
        for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,action),(UC_ARM_REG_R2,1),
                    (UC_ARM_REG_R3,1),(UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
            uc.reg_write(r,v)
        uc.emu_start(0x1402f301,stop,count=6000)
        assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
        assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
        return uc.reg_read(UC_ARM_REG_R0)
    assert bytes(uc.mem_read(state,64))==bytes(64)
    assert takeover(1)==1 and not writes
    assert takeover(0)==1 and writes==[(0x400061b4,1),(0x400061b4,0x10000)]
    put(0x400061b4,0) # modeled completion of both commanded flushes
    assert takeover(0)==2 and get(state)==2
    if fault=='replacement':put(0x400061ac,1)
    if fault=='epoch':put(0x200023e8,10)
    for r,v in ((UC_ARM_REG_R0,ctx),(UC_ARM_REG_R1,1),(UC_ARM_REG_R2,1),
                (UC_ARM_REG_SP,sp),(UC_ARM_REG_LR,stop|1)):
        uc.reg_write(r,v)
    uc.emu_start(0x1402f901,stop,count=6000)
    assert uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_SP)==sp
    assert uc.reg_read(UC_ARM_REG_PRIMASK)==0
    assert uc.reg_read(UC_ARM_REG_R0)==(2 if fault is None else 4)
    assert sum(a==0x400061b0 for a,v in writes)==int(fault is None)
    assert get(0x400061bc)==(0x90009 if fault in ('mailbox','replacement','epoch') else 0x80008)
    assert get(state)==(3 if fault=='replacement' else 2 if fault in ('mailbox','epoch') else 4)
    if fault is None:
        assert get(ctx+0x120)==0x10005a42
        assert bytes(uc.mem_read(ctx+0x124,2))==bytes(2)
        assert get(0x20003cac+20)==2
    return sp-low[0]
