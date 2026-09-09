import hashlib
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_bounded_task_list(tmp_path):
    exe=tmp_path/'task-list'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/reader_task_list_test.c'),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)


def test_stock_task_pool_and_traversal():
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest()==STOCK_SHA
    elements=parse_primary_elements(image)
    def raw(address,length):
        e=next(e for e in elements if e.destination<=address and address+length<=e.runtime_end)
        offset=e.file_offset_for_runtime(address)
        return image[offset:offset+length]
    # Builder: increment index, advance 44 bytes, stop at 16 records.
    assert raw(0x100167a2,8)==bytes.fromhex('01362c32102eddd1')
    # List head, active-count, and fixed pool literals.
    assert raw(0x100167e0,12)==bytes.fromhex('600000100400001048770010')
    # Tail termination sets current record's next (+40) to zero.
    assert raw(0x100167cc,4)==bytes.fromhex('00239362')
    # Signal scans next (+40), exiting at null or after waking a match.
    assert raw(0x10016600,8)==bytes.fromhex('a46a14b1002becd0')
    assert raw(0x100165e2,6)==bytes.fromhex('a268aa420bd1')
    assert raw(0x10016828,6)==bytes.fromhex('014b18687047')
    assert raw(0x10016830,4)==bytes.fromhex('60000010')
