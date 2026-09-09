"""Offline hook ABI/placement, not hardware execution or boot delivery proof."""
import subprocess
import hashlib
import struct
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from scan_thumb_calls import branch_target
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_setup_hook_arm(tmp_path):
    stock=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(stock).hexdigest()==STOCK_SHA
    element=next(e for e in parse_primary_elements(stock)
                 if e.destination<=0x1001209c<e.runtime_end)
    offset=element.file_offset_for_runtime(0x1001209c)
    displaced=stock[offset:offset+4]
    assert displaced==bytes.fromhex('c0f8bc11')
    results=[]
    for attempt in range(2):
        out=tmp_path/str(attempt)
        out.mkdir()
        common=['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3','-mthumb']
        subprocess.run(common+['-c',str(ROOT/'tests/reader_setup_hook.S'),
                               '-o',str(out/'hook.o')],check=True)
        subprocess.run(common+['-Oz','-ffreestanding','-fno-builtin',
            '-fno-stack-protector','-fstack-usage','-I',str(ROOT/'firmware'),
            '-c',str(ROOT/'tests/reader_setup_arm_probe.c'),'-o',str(out/'helper.o')],check=True)
        elf=out/'probe.elf'
        subprocess.run(['ld.lld','-T',str(ROOT/'tests/reader-setup-link-probe.ld'),
                        str(out/'hook.o'),str(out/'helper.o'),'-o',str(elf)],check=True)
        dis=subprocess.check_output(['llvm-objdump','-d',str(elf)],text=True)
        (out/'disassembly.txt').write_text(dis)
        assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)])
        sections=[]
        for name in ('setup_patch','setup_hook','setup_helper'):
            path=out/(name+'.bin')
            subprocess.run(['llvm-objcopy','--dump-section',f'.{name}={path}',str(elf)],check=True)
            sections.append(path.read_bytes())
        results.append(sections)
        patch,hook,helper=sections
        assert [len(x) for x in sections]==[4,42,32]
        assert branch_target(0x1001209c,*struct.unpack('<HH',patch),include_tail=True)==0x10017ea0
        # Save 24 bytes of volatile registers/LR, then 8 bytes for APSR/pad.
        assert hook[:10]==bytes.fromhex('2de90f50eff3008003b4')
        assert branch_target(0x10017eaa,*struct.unpack_from('<HH',hook,10))==0x10017ec0
        # Restore APSR before restoring r0 (which carried the saved flags).
        assert hook[14:24]==bytes.fromhex('03bc80f30088bde80f50')
        assert hook[24:28]==displaced
        assert branch_target(0x10017ebc,*struct.unpack_from('<HH',hook,28),include_tail=True)==0x100120a0
        assert hook[32:]==bytes.fromhex('42f6017cc2f2000c6047')
        body=dis.split('<tt_probe_setup_observe>:')[1]
        assert body.index('mrs')<body.index('cpsid')<body.index('ldr\tr2')<body.index('strlo')<body.index('dmb')<body.index('msr')
        assert 'cpsie' not in body and '\tbl\t' not in body
        assert '\t0\tstatic' in (out/'helper.su').read_text()
        # Saturation is implemented by ADD carry and conditional store:
        # current ffffffff yields carry=1, so the zero result is not stored.
        assert helper[8:16]==bytes.fromhex('0a68013238bf0a60')
        assert helper[-4:]==struct.pack('<I',0x20003ffc)
    assert results[0]==results[1]
