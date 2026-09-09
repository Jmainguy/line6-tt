"""Offline branch/opcode verification, not execution of this hook on a CPU."""
import hashlib
import struct
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target


def test_stock_candidate_hook_layout(tmp_path):
    obj, elf = tmp_path / 'id.o', tmp_path / 'id.elf'
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                    '-mthumb','-c',str(ROOT/'tests/request_id_hook_probe.S'),
                    '-o',str(obj)],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',
                    str(ROOT/'tests/request_id_hook_probe.ld'),str(obj),'-o',str(elf)],check=True)
    sections = {}
    for name in ('id_patch','probe'):
        out=tmp_path/(name+'.bin')
        subprocess.run(['llvm-objcopy','--dump-section',f'.{name}={out}',str(elf)],check=True)
        sections[name]=out.read_bytes()
    patch=sections['id_patch']
    assert patch[4:] == bytes.fromhex('00bf00bf00bf')
    assert branch_target(0x10082288,*struct.unpack('<HH',patch[:4]),include_tail=True)==0x10089e34
    dis=subprocess.check_output(['llvm-objdump','-d',str(elf)],text=True)
    assert 'movle\tr4, #0x1' in dis and 'movmi\tr3, #0x1' in dis
    assert '0x10082292' in dis
    assert 'There are no relocations' in subprocess.check_output(['llvm-readelf','-r',str(elf)],text=True)
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest()==STOCK_SHA
    element=next(e for e in parse_primary_elements(image) if e.destination<=0x10082288<e.runtime_end)
    offset=element.file_offset_for_runtime(0x10082288)
    assert image[offset:offset+10]==bytes.fromhex('d5f8fc43631cc5f8fc33')
    # Candidate steps represented by the assembled signed comparisons. This
    # arithmetic check complements, but is not emulation of, the exact bytes.
    for candidate in (0,1,2,0x7ffffffe,0x7fffffff,0x80000000,0xfffffffe,0xffffffff):
        chosen=candidate if 0<candidate<=0x7fffffff else 1
        nxt=1 if chosen==0x7fffffff else chosen+1
        assert 1<=chosen<=0x7fffffff and 1<=nxt<=0x7fffffff
    print(f'ID hook bytes={len(sections["probe"])}')
