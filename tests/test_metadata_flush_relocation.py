"""Combined metadata/flush flash fit, reproducibility and SRAM reclamation.

No package is installed and the stock image extension exists only in memory.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined, ROOT
sys.path.insert(0, str(ROOT / 'tools'))
from probe_spifi_tail import extend_for_offline_test
from probe_prime_corrections import compose_with_extension_for_offline_test


def test_combined_relocation():
    baseline = combined('--with-spifi-metadata-task-entry')
    first = combined('--with-spifi-metadata-flush')
    second = combined('--with-spifi-metadata-flush')
    before = {p.name: p.read_bytes() for p in baseline.glob('*.bin')}
    after = {p.name: p.read_bytes() for p in first.glob('*.bin')}
    assert after == {p.name: p.read_bytes() for p in second.glob('*.bin')}
    assert set(after) == set(before) - {'usb-gap-flush.bin'} | {'spifi-flush.bin'}
    for name in before.keys() & after.keys():
        assert before[name] == after[name], name
    assert len(before['usb-gap-flush.bin']) == 532
    assert len(after['spifi-flush.bin']) == 542
    layout = (first / 'ahb-layout.txt').read_text()
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert re.search(r'\.usb_gap_flush\s+PROGBITS\s+1402e000\s+\w+\s+00021e', layout)
    assert re.search(r'\.flush_state\s+PROGBITS\s+2000d694\s+\w+\s+000024', layout)
    assert re.search(r'1402e001\s+\d+\s+FUNC\s+GLOBAL.*\btt_probe_flush_entry\b', layout)
    # Every allocated section is excluded from the reclaimed interval.
    for address, length in re.findall(r'\]\s+\S+\s+PROGBITS\s+([0-9a-f]+)\s+\w+\s+([0-9a-f]+)', layout):
        start, size = int(address, 16), int(length, 16)
        assert not size or start + size <= 0x2000d480 or start >= 0x2000d694
    # Preserve all current flash components in a single bounded format probe.
    pieces = [(0x1402d100, 'metadata-observer.bin'),
              (0x1402d400, 'metadata-transmit.bin'),
              (0x1402da00, 'metadata-task-account.bin'),
              (0x1402dc00, 'metadata-task-start.bin'),
              (0x1402dd00, 'metadata-io.bin'),
              (0x1402df00, 'metadata-task-entry.bin'),
              (0x1402e000, 'spifi-flush.bin')]
    payload = bytearray(b'\xff' * (0x1402e21e - 0x1402d100))
    end = 0x1402d100
    for address, name in pieces:
        assert address >= end
        data = after[name]
        offset = address - 0x1402d100
        payload[offset:offset + len(data)] = data
        end = address + len(data)
    assert end == 0x1402e21e
    stock = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    extend_for_offline_test(stock, bytes(payload))
    # The real built flash payload and all three stock PRIME corrections
    # coexist without relaxing either transform's pinned-source contract.
    composed = compose_with_extension_for_offline_test(stock, bytes(payload))
    assert composed == compose_with_extension_for_offline_test(stock, bytes(payload))
