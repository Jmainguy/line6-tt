"""Offline admission/wake machine-code checks, not live scheduler validation."""
import re
import struct
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from scan_thumb_calls import branch_target


def test_capture_task_admission_and_wake():
    baseline=combined('--with-flush-capture')
    one=combined('--with-flush-capture-task')
    two=combined('--with-flush-capture-task')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes()==(one/path.name).read_bytes(),path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes()==(two/path.name).read_bytes(),path.name
    code=(one/'flush-capture-task.bin').read_bytes()
    assert len(code)==176
    # Trusted quiescence==1, thread mode, privilege and mask admission.
    assert code[4:0x12]==bytes.fromhex('eff30582eff31481012808bf002a')
    assert code[0x18:0x26]==bytes.fromhex('11f00100fad1eff31180eff31381')
    assert code[0x2a:0x36]==bytes.fromhex('eff3108572b60db1002614e0')
    assert code[0x3e:0x4a]==bytes.fromhex('0f28f7d888424ff000060ad1')
    # Capture under guard, followed by restoring the saved PRIMASK.
    assert branch_target(0x2000d9fe,*struct.unpack('<HH',code[0x5a:0x5e]))==0x2000d954
    assert code[0x60:0x68]==bytes.fromhex('bff35f8f85f31088')
    # No wake if not attempted or if result NONE(1). ERROR(0) still wakes.
    assert code[0x68:0x72]==bytes.fromhex('002ed3d0012cd1d00020')
    assert branch_target(0x2000da16,*struct.unpack('<HH',code[0x72:0x76]))==0x200037a8
    # Wake failure: remask, set events/submission sticky failure, restore mask.
    assert code[0x7e:0x96]==bytes.fromhex(
        'eff3108072b600248a670849ca61bff35f8f80f31088bee7')
    assert struct.unpack('<6I',code[0x98:])==(0x10007744,0x10004b5c,
        0x200023e8,0x10000008,0x2000384c,0x20003cac)
    dis=subprocess.check_output(['llvm-objdump','-d','--section=.flush_capture_task',
                                 str(one/'ahb-state.elf')],text=True)
    assert len(re.findall(r'\tbl\s',dis))==2
    layout=(one/'ahb-layout.txt').read_text()
    assert re.search(r'\.flush_capture_task\s+PROGBITS\s+2000d9a4\s+\w+\s+0000b0',layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert (one/'flush_capture_task.su').read_text().endswith('tt_probe_flush_capture_task\t16\tstatic\n')
    assert 0x2000dc00-0x2000da54==428
    entry=(one/'flush-capture-entry.bin').read_bytes()
    assert len(entry)==20
    assert entry[:12]==bytes.fromhex('10b56c46ec462cf0070ce546')
    assert branch_target(0x2000da60,*struct.unpack('<HH',entry[12:16]))==0x2000d9a4
    assert entry[16:]==bytes.fromhex('a54610bd')
    assert re.search(r'\.flush_capture_entry\s+PROGBITS\s+2000da54\s+\w+\s+000014',layout)
    assert 0x2000dc00-0x2000da68==408
