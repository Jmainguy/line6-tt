import re
import struct
import sys
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from scan_thumb_calls import branch_target


@pytest.mark.parametrize('base,option,address', [
    ('--with-spifi-flush','--with-flash-metadata',0x2000d480),
    ('--with-completion-retire-task','--with-ram-flash-metadata',0x20003f2c)])
def test_metadata_combined_preserves_previous_binary_sections(base,option,address):
    baseline = combined(base)
    one = combined(option)
    two = combined(option)
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    assert len((one/'flash-metadata.bin').read_bytes()) == 108
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(rf'\.flash_metadata\s+PROGBITS\s+{address:08x}\s+\w+\s+00006c', layout)
    assert re.search(rf'{address+1:08x}\s+108\s+FUNC\s+GLOBAL.*tt_flash_metadata_probe', layout)
    if address == 0x20003f2c:
        assert not (one/'spifi-flush.bin').exists()
        assert (one/'usb-gap-flush.bin').read_bytes() == (baseline/'usb-gap-flush.bin').read_bytes()
    assert (one/'flash_metadata.su').read_text().strip().endswith('\t8\tstatic')


def test_metadata_adapter_preserves_full_ram_candidate():
    baseline = combined('--with-ram-flash-metadata')
    one = combined('--with-ram-metadata-adapter')
    two = combined('--with-ram-metadata-adapter')
    assert {p.name for p in one.glob('*.bin')} == (
        {p.name for p in baseline.glob('*.bin')} | {'metadata-adapter.bin'})
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    assert len((one/'metadata-adapter.bin').read_bytes()) == 134
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.metadata_adapter\s+PROGBITS\s+10089ef0\s+\w+\s+000086', layout)
    assert re.search(r'10089ef1\s+\d+\s+FUNC\s+GLOBAL.*tt_flash_metadata_admit_probe', layout)
    assert re.search(r'20003f2d\s+108\s+FUNC\s+GLOBAL.*tt_flash_metadata_probe', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
    assert (one/'metadata_adapter.su').read_text().strip().endswith('\t16\tstatic')
    assert not (one/'spifi-flush.bin').exists()


def test_metadata_aligned_entry_preserves_full_adapter_candidate():
    baseline = combined('--with-ram-metadata-adapter')
    one = combined('--with-ram-metadata-entry')
    two = combined('--with-ram-metadata-entry')
    assert {p.name for p in one.glob('*.bin')} == (
        {p.name for p in baseline.glob('*.bin')} | {'metadata-entry.bin'})
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    entry = (one/'metadata-entry.bin').read_bytes()
    assert len(entry) == 54
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(rf'\.metadata_entry\s+PROGBITS\s+10089f78\s+\w+\s+{len(entry):06x}', layout)
    assert re.search(r'10089f79\s+\d+\s+FUNC\s+GLOBAL.*tt_flash_metadata_aligned_entry', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)


def test_metadata_guard_preserves_full_entry_candidate():
    baseline = combined('--with-ram-metadata-entry')
    one = combined('--with-ram-metadata-guard')
    two = combined('--with-ram-metadata-guard')
    assert {p.name for p in one.glob('*.bin')} == (
        {p.name for p in baseline.glob('*.bin')} | {'metadata-guard.bin'})
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    guard = (one/'metadata-guard.bin').read_bytes()
    assert len(guard) == 214
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.metadata_guard\s+PROGBITS\s+2000d6b8\s+\w+\s+0000d6', layout)
    for address, symbol in [(0x200023e8, 'tt_metadata_epoch'),
                            (0x200023ec, 'tt_metadata_capture'),
                            (0x200023ec, 'tt_probe_capture'),
                            (0x2000d6b9, 'tt_flash_metadata_guard_probe')]:
        assert re.search(rf'{address:08x}\s+\d+\s+\w+\s+GLOBAL.*\b{symbol}\b', layout)
    assert (one/'metadata_guard.su').read_text().strip().endswith('\t40\tstatic')
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)


def test_metadata_result_preserves_full_guard_candidate():
    baseline = combined('--with-ram-metadata-guard')
    one = combined('--with-ram-metadata-result')
    two = combined('--with-ram-metadata-result')
    assert {p.name for p in one.glob('*.bin')} == (
        {p.name for p in baseline.glob('*.bin')} | {'metadata-result.bin'})
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    assert len((one/'metadata-result.bin').read_bytes()) == 44
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.metadata_result\s+PROGBITS\s+2000d790\s+\w+\s+00002c', layout)
    assert re.search(r'2000d791\s+\d+\s+FUNC\s+GLOBAL.*tt_flash_metadata_result_probe', layout)
    assert (one/'metadata_result.su').read_text().strip().endswith('\t24\tstatic')
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)


def test_metadata_branch_preserves_full_result_candidate():
    baseline = combined('--with-ram-metadata-result')
    one = combined('--with-ram-metadata-branch')
    two = combined('--with-ram-metadata-branch')
    assert {p.name for p in one.glob('*.bin')} == (
        {p.name for p in baseline.glob('*.bin')} | {'metadata-branch.bin'})
    for path in baseline.glob('*.bin'):
        assert path.read_bytes() == (one/path.name).read_bytes(), path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes() == (two/path.name).read_bytes(), path.name
    assert len((one/'metadata-branch.bin').read_bytes()) == 20
    layout = (one/'ahb-layout.txt').read_text()
    assert re.search(r'\.metadata_claim_branch\s+PROGBITS\s+10089fb0\s+\w+\s+000014', layout)
    for address, symbol in [(0x10089fb1, 'tt_flash_metadata_claim_branch'),
                            (0x10017343, 'tt_metadata_legacy_custom')]:
        assert re.search(rf'{address:08x}\s+\d+\s+\w+\s+GLOBAL.*\b{symbol}\b', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)


def test_metadata_lower_and_hook_change_only_audited_sections():
    base = combined('--with-ram-metadata-branch')
    lower = combined('--with-ram-metadata-lower')
    hook = combined('--with-ram-metadata-hook')
    again = combined('--with-ram-metadata-hook')
    assert {p.name for p in lower.glob('*.bin')} == (
        {p.name for p in base.glob('*.bin')} | {'metadata-lower.bin'})
    for p in base.glob('*.bin'):
        assert p.read_bytes() == (lower/p.name).read_bytes(), p.name
    assert len((lower/'metadata-lower.bin').read_bytes()) == 66
    changed = {p.name for p in lower.glob('*.bin') if p.read_bytes() != (hook/p.name).read_bytes()}
    expected = {'ahb-code.bin', 'reader-code.bin', 'ahb-experimental-code.bin',
                'usb_reset_patch.bin', 'setup_patch.bin', 'setup_copy_patch.bin', 'metadata-branch.bin'}
    assert changed == expected
    for p in hook.glob('*.bin'):
        assert p.read_bytes() == (again/p.name).read_bytes(), p.name
    # Every non-near delta is a recovered target relocation; pin its byte span.
    spans = {'reader-code.bin': {0x320, 0x342}, 'ahb-experimental-code.bin': {0xa66},
             'usb_reset_patch.bin': {2}, 'setup_patch.bin': {2},
             'setup_copy_patch.bin': {2}, 'metadata-branch.bin': {0x12}}
    for name, offsets in spans.items():
        a, b = (lower/name).read_bytes(), (hook/name).read_bytes()
        assert len(a) == len(b)
        assert {i for i in range(len(a)) if a[i] != b[i]} == offsets
    for name, site in [('usb_reset_patch.bin', 0x100125b6),
                       ('setup_patch.bin', 0x1001209c), ('setup_copy_patch.bin', 0x1001283a)]:
        before = branch_target(site, *struct.unpack('<HH', (lower/name).read_bytes()), include_tail=True)
        after = branch_target(site, *struct.unpack('<HH', (hook/name).read_bytes()), include_tail=True)
        assert after == before + 12
    a, b = (lower/'reader-code.bin').read_bytes(), (hook/'reader-code.bin').read_bytes()
    for offset in (0x31e, 0x340):
        site = 0x10089930 + offset
        assert branch_target(site, *struct.unpack_from('<HH', b, offset)) == (
            branch_target(site, *struct.unpack_from('<HH', a, offset)) + 12)
    assert len((hook/'ahb-code.bin').read_bytes()) == 3078
    layout = (hook/'ahb-layout.txt').read_text()
    assert re.search(r'20003f99\s+\d+\s+FUNC\s+GLOBAL.*tt_flash_metadata_lower_entry', layout)
    assert re.search(r'10017347\s+\d+\s+\w+\s+GLOBAL.*tt_metadata_legacy_custom', layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b', layout)
