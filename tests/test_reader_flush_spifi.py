"""Real diagnostic code linked into flash; state stays in candidate RAM."""
import re
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_flush_arm import ROOT, build
sys.path.insert(0, str(ROOT / 'tools'))
from probe_spifi_tail import extend_for_offline_test, START, END
from analyze_spifi_footprint import analyze


def test_flush_flash_fit_and_preservation(tmp_path):
    one = build(tmp_path/'one', 'reader-flush-spifi-probe.ld')
    two = build(tmp_path/'two', 'reader-flush-spifi-probe.ld')
    for name in ('probe', 'flush_state'):
        assert (one/name).read_bytes() == (two/name).read_bytes()
    code = (one/'probe').read_bytes()
    assert len(code) == 542
    assert (one/'flush_state').read_bytes() == bytes(36)
    assert len(code) < END-START
    layout = subprocess.check_output(['llvm-readelf', '-S', '-s', '-r', str(one/'probe.elf')], text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert re.search(r'\.probe\s+PROGBITS\s+1402d100\s+', layout)
    assert re.search(r'\.flush_state\s+PROGBITS\s+2000d694\s+\w+\s+000024', layout)
    dis = subprocess.check_output(['llvm-objdump', '-d', str(one/'probe.elf')], text=True)
    assert '<__Thumbv7ABSLongThunk_tt_stock_cancel_sleep>' in dis
    assert (one/'flush.su').read_text().strip().endswith('\t24\tstatic')
    # Literal RAM pointers are not silently relocated into read-only flash.
    for address in (0x2000D694, 0x200023E8, 0x20003CAC):
        assert struct.pack('<I', address) in code
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    candidate = extend_for_offline_test(stock, code)
    split = struct.unpack_from('<I', stock, 4)[0]
    offset = split + START-0x14010000
    assert candidate[offset:offset+len(code)] == code
    assert candidate[0x34:len(stock)] == stock[0x34:]
    assert analyze(candidate)['sector_erases'] == [0x10000, 0x30000]
    print(f'flash code={len(code)} RAM state=36 remaining raw={END-START-len(code)}')
