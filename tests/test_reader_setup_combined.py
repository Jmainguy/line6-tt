"""Combined loadable layout evidence, not proof of TT loader execution."""
import re
import struct
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target
from audit_reader_stack import audit


def test_combined_setup_observer():
    builds=[]
    for _ in range(2):
        output=subprocess.check_output(['bash',str(ROOT/'tools/build_ahb_state_probe.sh'),
                                        '--with-setup-observer'],text=True)
        builds.append(Path(output.split('Offline state probe: ')[1].strip()))
    first,second=builds
    for name,size in [('ahb-code.bin',3034),('ahb-state.bin',852),
                      ('ahb-experimental-code.bin',4052),('reader-code.bin',852),
                      ('setup_patch.bin',4),('usb_reset_patch.bin',4),('setup_copy_patch.bin',4)]:
        data=(first/name).read_bytes()
        assert len(data)==size and data==(second/name).read_bytes()
    assert (first/'ahb-state.bin').read_bytes()==b'TTB3'+bytes(848)
    layout=(first/'ahb-layout.txt').read_text()
    assert re.search(r'\.ahb_state\s+PROGBITS\s+200020a4',layout)
    assert re.search(r'200023e8\s+4\s+OBJECT\s+LOCAL.*epoch',layout)
    assert re.search(r'200023ec\s+12\s+OBJECT\s+GLOBAL.*tt_probe_capture',layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert 0x200020a4+852<=0x20002400
    assert 0x20002400+4052==0x200033d4<0x20004000
    near=(first/'ahb-code.bin').read_bytes()
    patch=(first/'setup_patch.bin').read_bytes()
    assert branch_target(0x1001209c,*struct.unpack('<HH',patch),include_tail=True)==0x10017ec8
    hook=near[0x10017ec8-0x1001731c:0x10017ee8-0x1001731c]
    assert hook[:10]==bytes.fromhex('2de90f50eff3008003b4')
    assert branch_target(0x10017ed2,*struct.unpack_from('<HH',hook,10))==0x10017ea0
    assert hook[14:28]==bytes.fromhex('03bc80f30088bde80f50c0f8bc11')
    assert branch_target(0x10017ee4,*struct.unpack_from('<HH',hook,28),include_tail=True)==0x100120a0
    assert len(hook)==32  # shared veneer is now before the hook
    assert near[0x10017ea0-0x1001731c:0x10017eaa-0x1001731c]==bytes.fromhex('43f2ad3cc2f2000c6047')
    assert near[0x10017eaa-0x1001731c:0x10017eb4-0x1001731c]==bytes.fromhex('43f2c13cc2f2000c6047')
    reset_patch=(first/'usb_reset_patch.bin').read_bytes()
    assert branch_target(0x100125b6,*struct.unpack('<HH',reset_patch))==0x10017d1c
    reset=near[0x10017d1c-0x1001731c:0x10017d42-0x1001731c]
    # Save entry mask, disable interrupts, keep it on stack across both calls.
    assert reset[:12]==bytes.fromhex('2de90f50eff3108072b603b4')
    assert branch_target(0x10017d28,*struct.unpack_from('<HH',reset,12))==0x10017ea0
    assert branch_target(0x10017d2c,*struct.unpack_from('<HH',reset,16))==0x10017eaa
    assert reset[20:34]==bytes.fromhex('03bcbff35f8f80f31088bde80f50')
    assert branch_target(0x10017d3e,*struct.unpack_from('<HH',reset,34),include_tail=True)==0x10011914
    # Both nested helpers restore the mask they see, never unconditionally
    # enable IRQs. Thus the outer saved entry mask is restored only at exit.
    dis=(first/'ahb-disassembly.txt').read_text()
    for name in ('tt_probe_setup_observe','tt_probe_policy_revoke'):
        body=dis.split(f'<{name}>:')[1].split('\n\n')[0]
        assert body.index('mrs')<body.index('cpsid')<body.index('msr')
        assert 'cpsie' not in body
        assert re.search(r'mrs\tr0, primask',body)
        assert re.search(r'msr\tprimask, r0',body)
    helper=(first/'ahb-experimental-code.bin').read_bytes()[0xaf8:0xb18]
    assert helper[-4:]==struct.pack('<I',0x200023e8)
    assert '\t0\tstatic' in (first/'reader_setup.su').read_text()
    assert '\t32\tstatic' in (first/'reader_setup.su').read_text()
    copy_patch=(first/'setup_copy_patch.bin').read_bytes()
    assert branch_target(0x1001283a,*struct.unpack('<HH',copy_patch))==0x10017ee8
    entry=near[0x10017ee8-0x1001731c:]
    assert branch_target(0x10017ee8,*struct.unpack_from('<HH',entry),include_tail=True)==0x10017eec
    assert entry[4:]==bytes.fromhex('43f2993cc2f2000c6047')
    copy=dis.split('<tt_probe_setup_copy>:')[1].split('\n\n')[0]
    assert copy.count('mrs')==2 and copy.count('cpsid i')==2 and copy.count('msr')==2
    assert copy.index('msr')<copy.index('<__Thumbv7ABSLongThunk_tt_stock_setup_copy>')<copy.rindex('cpsid')
    assert copy.index('cmp\tr0, #0x8')<copy.index('ldr\tr5, [r6]')<copy.index('ldr\tr2, [r4]')<copy.index('ldr\tr4, [r6]')
    assert '0x200023ec' in copy and '0x400061ac' in copy
    assert len(re.findall(r'\sbl\s',copy))==1 and 'cpsie' not in copy
    stock_thunk=dis.split('<__Thumbv7ABSLongThunk_tt_stock_setup_copy>:')[1]
    assert 'movw\tr12, #0x1ee5' in stock_thunk and 'movt\tr12, #0x1001' in stock_thunk
    guarded=dis.split('<tt_probe_reader_dispatch_guarded>:')[1].split('\n\n')[0]
    assert guarded.count('mrs')==1 and guarded.count('cpsid i')==1 and guarded.count('msr')==1
    assert '0x400061ac' in guarded
    assert guarded.index('cpsid')<guarded.index('<tt_setup_capture_matches>')<guarded.index('<tt_probe_reader_dispatch>')
    match=dis.split('<tt_setup_capture_matches>:')[1].split('\n\n')[0]
    assert '0x200023e8' in match and '0x200023ec' in match
    assert match.index('cmp\tr4, r5')<match.index('cmp\tr4, r1')<match.index('subs\tr0, r0, r2')
    assert len(re.findall(r'\sbl\s',guarded))==2 and 'cpsie' not in guarded
    # Success returns through the DMB/MSR block, not the unowned early exit.
    assert re.search(r'<tt_probe_reader_dispatch>[^\n]*\n[^\n]*\tb\t0x20003012',guarded)
    assert 'msr\tprimask, r8' in guarded
    snapshot=dis.split('<tt_probe_out_snapshot>:')[1].split('\n\n')[0]
    sampler=dis.split('<tt_probe_usb_sample>:')[1].split('\n\n')[0]
    assert snapshot.count('mrs')==snapshot.count('cpsid i')==snapshot.count('msr')==1
    assert 'msr\tprimask, r9' in snapshot and 'cpsie' not in snapshot
    assert snapshot.count('<tt_probe_usb_sample>')==2
    assert snapshot.index('<tt_probe_usb_sample>')<snapshot.index('ldrb')<snapshot.rindex('<tt_probe_usb_sample>')<snapshot.index('msr')
    assert '0x100059ee' in snapshot and '0x2000d000' in snapshot
    assert sampler.count('dmb\tsy')==2 and not re.search(r'\sbl\s',sampler)
    # All three software-layout comparisons precede fixed dTD token access.
    assert sampler.index('cmp\tr6, r5')<sampler.index('ldr\tr4, [r4]')
    for address in ('0x200023e8','0x10005adc','0x2000d000','0x2000d004','0x400061ac'):
        assert address in sampler
    stack=(first/'reader_setup.su').read_text()
    assert 'tt_probe_out_snapshot\t112\tstatic' in stack
    assert 'tt_probe_usb_sample\t20\tstatic' in stack
    assert '__aeabi_memclr' not in dis
    vendor=dis.split('<tt_probe_vendor_reader>:')[1].split('\n\n')[0]
    assert vendor.count('mrs')==vendor.count('cpsid i')==vendor.count('msr')==1
    assert 'msr\tprimask, r7' in vendor and 'cpsie' not in vendor
    assert vendor.index('cmp\tr3, r1')<vendor.index('cpsid')<vendor.index('strh')
    assert vendor.index('<tt_setup_capture_matches>')<vendor.index('<tt_probe_out_snapshot>')<vendor.index('<tt_probe_reader_dispatch_guarded>')<vendor.index('msr')
    # Private body is at sp+20; snapshot destination and dispatch source agree.
    assert 'add\tr2, sp, #0x14' in vendor and 'add\tr3, sp, #0x14' in vendor
    assert 'tt_probe_vendor_reader\t88\tstatic' in stack
    # EXECUTE/phase 2 selects a bounded inline list scan under the outer mask.
    assert 'cmp.w\tr0, #0x340000' in vendor and 'cmpeq.w\tr11, #0x2' in vendor
    assert '0x10000060' in vendor and '0x10007748' in vendor and '0x10007a07' in vendor
    assert 'movs\tr2, #0x10' in vendor and 'subs\tr2, #0x1' in vendor
    assert vendor.index('cmp\tr7, r9')<vendor.index('udiv')<vendor.index('tst.w\tr8, r1')<vendor.index('add.w\tr7, r3, #0x28')
    # Invalid node/cycle/budget branches converge on rejection then restore,
    # bypassing snapshot and dispatch. Null terminator goes to capture check.
    assert re.search(r'cbz\tr2, 0x200032ea',vendor)
    assert re.search(r'200032d8:.*bne\t0x200032ea',vendor)
    assert re.search(r'200032b2:.*beq\t0x2000326e',vendor)
    assert re.search(r'200032f0:.*b\t0x2000331a',vendor)
    assert 'tt_probe_reader_dispatch_guarded\t40\tstatic' in stack
    assert 'tt_setup_capture_matches\t16\tstatic' in stack
    report=audit(first)
    assert report['known_frame_subtotal_bytes']==248
    assert report['largest_known_chain']==[
        'tt_probe_vendor_reader','tt_probe_reader_dispatch_guarded',
        'tt_probe_reader_dispatch','tt_probe_policy_prepare','tt_session_matches']
    assert '0x1000a1e8' in report['unmeasured_boundaries']
    assert 'tt_probe_policy_prepare: blx r5' in report['unmeasured_boundaries']
    assert not report['complete_stack_bound']
    with_stock=audit(first,stock_root=ROOT)
    assert with_stock['stock_kick_subtree_bytes']==32
    assert with_stock['known_frame_subtotal_bytes']==248
    assert '0x1000a1e8' not in with_stock['unmeasured_boundaries']
    assert not with_stock['complete_stack_bound']
    entry=(first/'ahb-experimental-code.bin').read_bytes()[0xf70:0xf96]
    assert len(entry)==38
    assert entry[:30]==bytes.fromhex(
        '10b56c4682b0ec462cf0070ce546d4f808c0cdf800c0d4f80cc0cdf804c0')
    assert branch_target(0x2000338e,*struct.unpack_from('<HH',entry,30))==0x200031e4
    assert entry[34:]==bytes.fromhex('a54610bd')
    aligned=(first/'ahb-experimental-code.bin').read_bytes()[0xf98:0xfac]
    assert len(aligned)==20
    assert aligned[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    assert branch_target(0x200033a4,*struct.unpack_from('<HH',aligned,12))==0x20002f18
    assert aligned[16:]==bytes.fromhex('a54610bd')
    for address,target in ((0x200033ac,0x20002ef8),(0x200033c0,0x20002818)):
        offset=address-0x20002400
        wrapper=(first/'ahb-experimental-code.bin').read_bytes()[offset:offset+20]
        assert wrapper[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
        assert branch_target(address+12,*struct.unpack_from('<HH',wrapper,12))==target
        assert wrapper[16:]==bytes.fromhex('a54610bd')
