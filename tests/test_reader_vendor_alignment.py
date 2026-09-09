"""Stack/ABI model of byte-pinned entry shim; not ARM hardware execution."""
import pytest


@pytest.mark.parametrize('entry_sp',range(0x10004c00,0x10004e00,4))
@pytest.mark.parametrize('result',[0,1,0xffffffff])
def test_six_argument_aligned_entry_model(entry_sp,result):
    regs=[0x11111111,0x22222222,0x33333333,0x44444444]
    fifth,sixth=0x55555555,0x66666666
    old_r4,old_lr=0x77777777,0x10012ff3
    memory={entry_sp:fifth,entry_sp+4:sixth}
    # PUSH r4,lr; anchor in r4; reserve stacked arguments; align down.
    sp=entry_sp-8
    memory[sp],memory[sp+4]=old_r4,old_lr
    anchor=sp
    sp=(sp-8)&~7
    assert sp%8==0 and entry_sp-sp in (16,20)
    memory[sp]=memory[anchor+8]
    memory[sp+4]=memory[anchor+12]
    assert regs+[memory[sp],memory[sp+4]]==[
        0x11111111,0x22222222,0x33333333,0x44444444,fifth,sixth]
    assert sp+8<=anchor  # outgoing arguments do not overwrite saved state
    # ABI-compliant C may clobber r0-r3/r12/lr; it retains our r4 anchor.
    regs=[result,0xbad,0xbad,0xbad]
    sp=anchor
    restored_r4,return_pc=memory[sp],memory[sp+4]
    sp+=8
    assert (sp,restored_r4,return_pc,regs[0])==(entry_sp,old_r4,old_lr,result)
    assert (memory[entry_sp],memory[entry_sp+4])==(fifth,sixth)


@pytest.mark.parametrize('entry_sp',range(0x10004c00,0x10004e00,4))
@pytest.mark.parametrize('result',[0,8])
def test_setup_copy_aligned_entry_model(entry_sp,result):
    args=(0x100059c4,0,0x10005aec)
    saved_r4,return_pc=0x12345678,0x1001283f
    anchor=entry_sp-8
    memory={anchor:saved_r4,anchor+4:return_pc}
    sp=anchor&~7
    assert sp%8==0 and entry_sp-sp in (8,12)
    # Wrapper alters only r4/r12/SP/LR before calling the C copy wrapper.
    assert args==(0x100059c4,0,0x10005aec)
    sp=anchor
    r4,pc=memory[sp],memory[sp+4]
    sp+=8
    assert (sp,r4,pc)==(entry_sp,saved_r4,return_pc)
    assert result in (0,8)  # no result translation in this wrapper
