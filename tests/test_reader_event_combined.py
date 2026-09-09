import re
import sys
import struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_event_pump_arm import build
from scan_thumb_calls import branch_target


def test_event_pump_combined(tmp_path):
    baseline=combined('--with-cancel-task')
    first=combined('--with-event-pump')
    second=combined('--with-event-pump')
    isolated=build(tmp_path/'isolated')
    for path in baseline.glob('*.bin'):
        expected=bytearray(path.read_bytes())
        if path.name=='ahb-state.bin':
            offset=0x200023e8-0x200020a4
            assert expected[offset:offset+4]==bytes(4)
            expected[offset:offset+4]=struct.pack('<I',1)
        elif path.name=='ahb-experimental-code.bin':
            # Same-size capture commit/match guards now reject boot epoch 1
            # as well as 0 and UINT32_MAX. Pin the complete binary delta.
            for offset,old,new in [(2944,1,2),(2948,3,4),(3122,0x65,0xa5),(3126,3,4)]:
                assert expected[offset]==old
                expected[offset]=new
        assert expected==(first/path.name).read_bytes(),path.name
    for path in first.glob('*.bin'):
        assert path.read_bytes()==(second/path.name).read_bytes(),path.name
    assert (first/'event-code.bin').read_bytes()==(isolated/'probe').read_bytes()
    assert len((first/'event-code.bin').read_bytes())==684
    assert (first/'events-state.bin').read_bytes()==bytes(124)
    layout=(first/'ahb-layout.txt').read_text()
    assert re.search(r'\.event_code\s+PROGBITS\s+200035a0\s+\w+\s+0002ac',layout)
    assert re.search(r'\.events_state\s+PROGBITS\s+2000384c\s+\w+\s+00007c',layout)
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert 'There are no relocations' in layout
    ingress=(first/'event-ingress.bin').read_bytes()
    assert len(ingress)==76
    assert ingress[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    assert ingress[16:20]==bytes.fromhex('a54610bd')
    assert ingress[20:42]==bytes.fromhex('0b4b984208bf002a01d0002070470029fbd00729f9d8')
    assert ingress[42:56]==bytes.fromhex('eff30582eff314800ab9c007f2d1')
    assert branch_target(0x20003906,*struct.unpack('<HH',ingress[62:66]),include_tail=True)==0x200035dc
    assert ingress[68:]==struct.pack('<II',0x100059c4,0x200023e8)
    assert re.search(r'200023e8\s+4\s+OBJECT\s+LOCAL.*epoch',layout)
    assert re.search(r'200023e8\s+0\s+NOTYPE\s+GLOBAL.*tt_event_epoch',layout)
    assert (first/'event_ingress.su').read_text().strip().endswith('\t0\tstatic')
    task=(first/'event-task.bin').read_bytes()
    assert len(task)==152
    assert task[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    assert task[16:20]==bytes.fromhex('a54610bd')
    def raw(address,size):
        return task[address-0x20003914:address-0x20003914+size]
    # Context/alignment, lower and upper stack-range bounds precede stores.
    assert raw(0x20003928,18)==bytes.fromhex('1c4a904208bf11f0030001d0042070471948')
    assert raw(0x2000393a,16)==bytes.fromhex('00f110029142f8d300f541729142f4d8')
    assert raw(0x2000394a,28)==bytes.fromhex(
        'eff30582eff3148303f001031a43ecd1eff31182eff313831a43e6d1')
    assert raw(0x20003966,16)==bytes.fromhex('eff3108272b622b1bff35f8f82f31088')
    assert raw(0x2000399c,16)==struct.pack('<IIII',0x100059c4,0x10004b5c,0x10007744,0x200023e8)
    assert branch_target(0x20003996,*struct.unpack('<HH',raw(0x20003996,4)),include_tail=True)==0x20003660
    assert (first/'event_task.su').read_text().strip().endswith('\t0\tstatic')
    for address in range(0x10004b60,0x10004e80):
        accepted=address%4==0 and 0x10004b6c<=address<=0x10004e60
        compiled=(address&3)==0 and address>=0x10004b5c+0x10 and address<=0x10004b5c+0x304
        assert accepted==compiled
    frame=(first/'event-frame.bin').read_bytes()
    assert len(frame)==30
    assert frame[:6]==bytes.fromhex('84b0cdf80ce0')  # reserve 16, save LR at +12
    assert branch_target(0x200039b2,*struct.unpack('<HH',frame[6:10]))==0x200039c0
    assert frame[10:18]==bytes.fromhex('ddf80ce004b07047')  # restore LR, SP, return
    assert frame[20:]==bytes.fromhex('42f6010cc1f2010c6047')  # stock Thumb entry
    assert re.search(r'\.event_frame\s+PROGBITS\s+200039ac\s+\w+\s+00001e',layout)
    retire=(first/'event-retire.bin').read_bytes()
    assert len(retire)==220
    assert retire[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    assert retire[16:20]==bytes.fromhex('a54610bd')
    assert branch_target(0x200039d8,*struct.unpack('<HH',retire[12:16]))==0x200039e0
    def retirement_raw(address,size):
        return retire[address-0x200039cc:address-0x200039cc+size]
    assert retirement_raw(0x20003a0e,6)==bytes.fromhex('eff3108172b6')
    assert retirement_raw(0x20003a40,8)==bytes.fromhex('bff35f8f81f31088')
    assert retirement_raw(0x20003a94,20)==struct.pack('<IIIII',
        0x10004e5c,0x100059c4,0x10007744,0xfffffd00,0x2000384c)
    # Success clears only active record (+96..108) and the private copy.
    assert retirement_raw(0x20003a84,14)==bytes.fromhex('c3e918009866c2e9000090600120')
    dis=(first/'ahb-disassembly.txt').read_text()
    body=dis.split('<tt_probe_event_retire>:')[1].split('\n\n')[0]
    assert not re.search(r'\sblx?\s',body)
    assert 'cpsie' not in body
    assert body.index('cmp\tr3, #0xf')<body.index('ldr\tr0, [r3, #0x78]')
    assert body.index('cmp\tr6, r4')<body.index('strd\tr0, r0, [r3, #96]')
    assert (first/'event_retire.su').read_text().strip().endswith('\t20\tstatic')
    assert re.search(r'\.event_retire\s+PROGBITS\s+200039cc\s+\w+\s+0000dc',layout)
    assert 0x20004000-0x20003aa8==1368
