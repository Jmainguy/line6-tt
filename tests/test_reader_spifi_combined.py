"""Opt-in flash relocation in the full offline build; never an installer."""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined, ROOT
sys.path.insert(0, str(ROOT/'tools'))
from probe_spifi_tail import extend_for_offline_test


def test_combined_flash_relocation_preserves_other_sections():
    baseline = combined('--with-completion-retire-task')
    first = combined('--with-spifi-flush')
    second = combined('--with-spifi-flush')
    for path in first.glob('*.bin'):
        assert path.read_bytes() == (second/path.name).read_bytes(), path.name
    changed = []
    for path in baseline.glob('*.bin'):
        if path.name == 'usb-gap-flush.bin':
            continue
        if path.read_bytes() != (first/path.name).read_bytes():
            changed.append(path.name)
    assert changed == [], changed
    assert not (first/'usb-gap-flush.bin').exists()
    code = (first/'spifi-flush.bin').read_bytes()
    assert len(code) == 542
    assert len((baseline/'usb-gap-flush.bin').read_bytes()) == 532
    layout = subprocess.check_output(['llvm-readelf','-S','-s','-r',str(first/'ahb-state.elf')], text=True)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert re.search(r'\.usb_gap_flush\s+PROGBITS\s+1402d100', layout)
    assert re.search(r'\.flush_state\s+PROGBITS\s+2000d694\s+\w+\s+000024', layout)
    stock = (ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    extend_for_offline_test(stock, code)  # in-memory format probe, not combined packaging
    print(f'combined flash bytes={len(code)} reclaimed gap bytes={len((baseline/"usb-gap-flush.bin").read_bytes())}')
