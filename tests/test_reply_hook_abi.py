"""Static hook branches and source layout only, not ARM execution."""
import hashlib
import struct
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target


def test_reply_hook_restores_stock_and_owned_paths(tmp_path):
    obj,elf=tmp_path/'reply.o',tmp_path/'reply.elf'
    subprocess.run(['clang','--target=armv7m-none-eabi','-mcpu=cortex-m3',
                    '-mthumb','-c',str(ROOT/'tests/reply_hook_abi_probe.S'),'-o',str(obj)],check=True)
    subprocess.run(['ld.lld','--fatal-warnings','-T',str(ROOT/'tests/reply_hook_abi_probe.ld'),
                    str(obj),'-o',str(elf)],check=True)
    data={}
    for name in ('reply_patch','probe'):
        out=tmp_path/(name+'.bin')
        subprocess.run(['llvm-objcopy','--dump-section',f'.{name}={out}',str(elf)],check=True)
        data[name]=out.read_bytes()
    assert len(data['reply_patch'])==4
    assert branch_target(0x10082fe8,*struct.unpack('<HH',data['reply_patch']),include_tail=True)==0x10089e5c
    code=data['probe']
    targets=[branch_target(0x10089e5c+i,*struct.unpack_from('<HH',code,i),include_tail=True)
             for i in range(0,len(code)-3,2)]
    assert 0x10082fec in targets and 0x1008301c in targets
    dis=subprocess.check_output(['llvm-objdump','-d',str(elf)],text=True)
    assert 'add\tr2, sp, #0x18' in dis and 'mov.w\tr3, #0x200' in dis
    assert 'push.w\t{r0, r1, r2, r3, r12, lr}' in dis
    assert 'pop.w\t{r0, r1, r2, r3, r12, lr}' in dis
    assert 'There are no relocations' in subprocess.check_output(['llvm-readelf','-r',str(elf)],text=True)
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest()==STOCK_SHA
    elements=parse_primary_elements(image)
    for addr,expected in (
        (0x10082fe8,'30463946'), # displaced moves
        (0x10082f94,'4ff40073fb60'), # 512-byte initial capacity
        (0x10082f9c,'c7f808d0'), # receive buffer is pre-hook SP
        (0x1008301c,'a54601e0'), # successful stack cleanup path
    ):
        e=next(e for e in elements if e.destination<=addr<e.runtime_end)
        off=e.file_offset_for_runtime(addr)
        raw=bytes.fromhex(expected)
        assert image[off:off+len(raw)]==raw
    assert bytes.fromhex('30463946') in code
    print(f'reply skeleton bytes={len(code)} additional_stack=24')
