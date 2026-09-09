"""Linked branch/displaced-byte verification, NOT stock CPU execution."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import pytest
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target


@pytest.mark.parametrize('real_helpers', [False, True])
def test_linked_entry_and_resume_branches(tmp_path, real_helpers):
    objects = []
    for source in ('frame_hook_abi_probe', 'frame_hook_trampoline_probe'):
        obj = tmp_path / (source + '.o')
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                        '-mthumb', *(['-DTT_REAL_ADMISSION_HELPERS'] if real_helpers else []),
                        '-c', str(ROOT / 'tests' / (source + '.S')),
                        '-o', str(obj)], check=True)
        objects.append(str(obj))
    if real_helpers:
        obj = tmp_path / 'helpers.o'
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
                        '-mthumb', '-Oz', '-ffreestanding', '-fno-builtin',
                        '-fstack-usage', '-I', str(ROOT / 'firmware'), '-c',
                        str(ROOT / 'tests/frame_hook_helpers_probe.c'), '-o', str(obj)],
                       check=True)
        objects.append(str(obj))
    elf = tmp_path / 'probe.elf'
    subprocess.run(['ld.lld', '--fatal-warnings', '-T',
                    str(ROOT / 'tests/frame_hook_trampoline_probe.ld'),
                    *objects, '-o', str(elf)], check=True)
    assert 'There are no relocations' in subprocess.check_output(
        ['llvm-readelf', '-r', str(elf)], text=True)
    symbols = {}
    for line in subprocess.check_output(['llvm-nm', str(elf)], text=True).splitlines():
        addr, _, name = line.split()
        symbols[name] = int(addr, 16) & ~1
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest() == STOCK_SHA
    elements = parse_primary_elements(image)
    sections = {}
    for name in ('probe', 'fixed_patch', 'streamed_patch', 'notification_patch'):
        out = tmp_path / (name + '.bin')
        subprocess.run(['llvm-objcopy', '--dump-section', f'.{name}={out}',
                        str(elf)], check=True)
        sections[name] = out.read_bytes()
    for name, entry in (('fixed', 0x100824cc), ('streamed', 0x100824fa),
                        ('notification', 0x1008257a)):
        patch = sections[name + '_patch']
        assert len(patch) == 4
        assert branch_target(entry, *struct.unpack('<HH', patch), include_tail=True) == \
            symbols[f'tt_probe_{name}_hook']
        original = symbols[f'tt_probe_original_{name}']
        off = original - 0x10089930
        trampoline = sections['probe'][off:off + 8]
        element = next(e for e in elements if e.destination <= entry < e.runtime_end)
        old = element.file_offset_for_runtime(entry)
        assert trampoline[:4] == image[old:old + 4]
        # B.W retains wrapper LR and skips the four-byte patched entry.
        assert struct.unpack_from('<H', trampoline, 6)[0] & 0xd000 == 0x9000
        assert branch_target(original + 4, *struct.unpack('<HH', trampoline[4:]),
                             include_tail=True) == entry + 4
        wrapper = symbols[f'tt_probe_{name}_hook']
        # Additional stack arguments add four bytes each before the first BL.
        extra = {'fixed': 0, 'streamed': 8, 'notification': 4}[name]
        for delta, expected in ((8 + extra, symbols['tt_probe_hook_enter']),
                                (18 + extra, original),
                                (28 + extra, symbols['tt_probe_hook_exit'])):
            off = wrapper + delta - 0x10089930
            assert branch_target(wrapper + delta,
                                 *struct.unpack_from('<HH', sections['probe'], off)) == expected
    # The next input .text section is four-byte aligned: two padding bytes.
    assert symbols['tt_probe_original_fixed'] - 0x10089930 == 128
    if not real_helpers:
        assert len(sections['probe']) == 158  # 126 wrappers + 2 pad + 24 thunks + 6 helpers
    else:
        state = tmp_path / 'state.bin'
        subprocess.run(['llvm-objcopy', '--dump-section', f'.frame_state={state}',
                        str(elf)], check=True)
        assert state.read_bytes() == bytes(12)
        assert symbols['tt_probe_frame_state'] == 0x200022e4
        layout = subprocess.check_output(['llvm-readelf', '-S', str(elf)], text=True)
        assert re.search(r'\.frame_state\s+PROGBITS\s+200022e4', layout)
        dis = subprocess.check_output(['llvm-objdump', '-d', str(elf)], text=True)
        for helper in ('enter', 'exit'):
            body = dis.split(f'<tt_probe_hook_{helper}>:')[1].split('\n\n')[0]
            assert 'cpsid i' in body and 'primask' in body and 'dmb' in body
        assert len(sections['probe']) == 264
        usage = (tmp_path / 'helpers.su').read_text().splitlines()
        stack = {line.split('\t')[0].split(':')[-1]: int(line.split('\t')[1])
                 for line in usage}
        assert stack == {'tt_probe_hook_enter': 0, 'tt_probe_hook_exit': 8}
        print(f'real admission code={len(sections["probe"])} state=12')
