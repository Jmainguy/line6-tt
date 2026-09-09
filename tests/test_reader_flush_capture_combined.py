"""Completed-flush stage fit/ABI, not a runtime quiescence proof."""
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined


def test_flush_capture_combined():
    baseline=combined('--with-completion-ack')
    one=combined('--with-flush-capture')
    two=combined('--with-flush-capture')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes()==(one/path.name).read_bytes(),path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes()==(two/path.name).read_bytes(),path.name
    code=(one/'flush-capture.bin').read_bytes()
    assert len(code)==80
    assert int.from_bytes(code[-4:],'little')==0x2000d694
    # Read saved owner into r1/r2, quiescent=1 into r3, restore frame,
    # then tail-branch with direction still in r0 to the existing ack stage.
    assert code[0x3e:0x4c]==bytes.fromhex('d4e907120123bde8b040fff770bf')
    dis=subprocess.check_output(['llvm-objdump','-d','--section=.flush_capture',
                                 str(one/'ahb-state.elf')],text=True)
    assert re.search(r'2000d99c:.*\tb.w\s+0x2000d880',dis)
    assert not re.search(r'\tblx?\s',dis)
    assert (one/'flush_capture.su').read_text().endswith('tt_probe_flush_capture\t16\tstatic\n')
    layout=(one/'ahb-layout.txt').read_text()
    assert re.search(r'\.flush_capture\s+PROGBITS\s+2000d954\s+\w+\s+000050',layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert 0x2000dc00-0x2000d9a4==604
