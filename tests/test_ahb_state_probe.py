"""Build the real bridge with experimental data-only placement, offline."""
import re
import subprocess
import pytest
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_thumb_calls import branch_target


@pytest.mark.parametrize('variant', ['', '--with-lifecycle', '--with-reply', '--split-reader', '--with-admission', '--with-ring', '--with-policy', '--with-id-hook', '--with-borrowed-reply'])
def test_data_only_relink_is_deterministic_and_initialized(variant):
    with_lifecycle = bool(variant)
    with_ring = variant == '--with-ring'
    borrowed = variant == '--with-borrowed-reply'
    with_id_hook = variant == '--with-id-hook' or borrowed
    with_policy = variant in ('--with-policy', '--with-id-hook') or borrowed
    with_admission = variant in ('--with-admission', '--with-ring') or with_policy
    split_reader = variant == '--split-reader' or with_admission
    with_reply = variant == '--with-reply' or split_reader
    builds = []
    for _ in range(2):
        command = ['bash', str(ROOT / 'tools/build_ahb_state_probe.sh')]
        if with_lifecycle:
            command.append(variant)
        result = subprocess.run(command,
                                text=True, capture_output=True, check=True)
        builds.append(Path(result.stdout.split('Offline state probe: ')[1].strip()))
    first, second = builds
    for name in ('ahb-hook.bin', 'ahb-code.bin', 'ahb-state.bin'):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    assert (first / 'ahb-hook.bin').read_bytes() == (first / 'hook.bin').read_bytes()
    state_size = 784 if with_policy else (588 if with_admission else (576 if with_lifecycle else 548))
    assert (first / 'ahb-state.bin').read_bytes() == b'TTB3' + bytes(state_size - 4)
    code = (first / 'ahb-code.bin').read_bytes()
    expected_size = 2718 if split_reader else (3134 if with_reply else (2954 if with_lifecycle else 2718))
    assert len(code) == expected_size
    assert 0x10018000 - (0x1001731C + len(code)) == 3300 - expected_size
    layout = (first / 'ahb-layout.txt').read_text()
    section_size = f'{state_size:06x}'
    assert re.search(r'\.ahb_state\s+PROGBITS\s+200020a4\s+\w+\s+' + section_size + r'\s+00\s+WA\s', layout)
    assert 'There are no relocations in this file.' in layout
    # Every named executable function remains in the original local bank.
    functions = re.findall(r'^\s*\d+:\s+([0-9a-f]+)\s+\d+\s+FUNC\s+.*$', layout, re.M)
    assert functions
    assert all(0x10000000 <= int(a, 16) < 0x10018000 or
               (split_reader and 0x10089930 <= int(a, 16) < 0x1008A000)
               for a in functions)
    code_section = 7 if with_id_hook else (6 if with_admission else 3)
    if with_lifecycle:
        for name in ('prepare', 'admitted', 'reply', 'poll', 'disconnect'):
            assert re.search(r'FUNC\s+GLOBAL\s+DEFAULT\s+' + str(code_section) + r'\s+tt_probe_' + name + r'\b', layout)
        assert re.search(r'200022c8\s+28\s+OBJECT.*tt_probe_state', layout)
        frames = [int(line.split('\t')[1]) for line in
                  (first / 'lifecycle.su').read_text().splitlines()]
        assert max(frames) == 16  # per-function frame, not total adapter stack
    if with_reply:
        reply_size, reply_name, reply_stack = (192, 'borrowed_route', 36) if borrowed else (180, 'route', 20)
        assert re.search(str(reply_size) + r'\s+FUNC\s+GLOBAL\s+DEFAULT\s+' + str(code_section) + r'\s+tt_probe_' + reply_name, layout)
        assert f'\t{reply_stack}\tstatic' in (first / 'reply.su').read_text()
        if borrowed:
            body = (first / 'ahb-disassembly.txt').read_text().split('<tt_probe_borrowed_route>:')[1].split('\n\n')[0]
            assert not re.search(r'\sblx?\s', body)
            assert 'cmp\tr1, #0x10' in body and 'cmp\tr1, #0x4' in body
    if split_reader:
        reader = (first / 'reader-code.bin').read_bytes()
        assert reader == (second / 'reader-code.bin').read_bytes()
        expected_reader = 1336 if borrowed else (1324 if with_id_hook else (1284 if with_policy else (908 if with_ring else (680 if with_admission else 416))))
        assert len(reader) == expected_reader
        assert 0x1008A000 - (0x10089930 + len(reader)) == 1744 - expected_reader
        assert re.search(r'\.reader_code\s+PROGBITS\s+10089930', layout)
    if with_admission:
        assert re.search(r'200022e4\s+12\s+OBJECT.*tt_probe_frame_state', layout)
        for name in ('fixed_patch', 'streamed_patch', 'notification_patch'):
            patch = (first / (name + '.bin')).read_bytes()
            assert len(patch) == 4
            assert patch == (second / (name + '.bin')).read_bytes()
        for name in ('fixed_hook', 'streamed_hook', 'notification_hook',
                     'original_fixed', 'original_streamed', 'original_notification',
                     'hook_enter', 'hook_exit'):
            assert re.search(r'FUNC\s+GLOBAL\s+DEFAULT\s+' + str(code_section) + r'\s+tt_probe_' + name + r'\b', layout)
    if with_ring:
        assert '\t36\tstatic' in (first / 'frame_ring.su').read_text()
        body = (first / 'ahb-disassembly.txt').read_text().split('<tt_probe_ring_submit>:')[1]
        assert not re.search(r'\sblx?\s', body)  # DMB inlined, no stock API calls
        # Exact compiled accounting/barrier/publication sequence, relative to
        # the ring function rather than its placement in this particular ELF.
        assert reader[680 + 196:680 + 204] == bytes.fromhex('9861bff35f8fd861')
        assert re.search(r'228\s+FUNC.*tt_probe_ring_submit', layout)
    if with_policy:
        assert re.search(r'200022f0\s+192\s+OBJECT.*tt_probe_policy\b', layout)
        assert re.search(r'200023b0\s+4\s+OBJECT.*tt_probe_policy_count', layout)
        for name, size in (('encode',120), ('revoke',64), ('submit',388)):
            assert re.search(str(size) + r'\s+FUNC.*tt_probe_policy_' + name, layout)
        stack = {line.split('\t')[0].split(':')[-1]: int(line.split('\t')[1])
                 for line in (first / 'read_policy.su').read_text().splitlines()}
        assert stack == {'tt_probe_policy_encode':32, 'tt_probe_policy_revoke':0,
                         'tt_probe_policy_submit':40, 'tt_read_poll':0}
    if with_id_hook:
        patch = (first / 'id_patch.bin').read_bytes()
        assert patch == (second / 'id_patch.bin').read_bytes()
        assert len(patch) == 10 and patch[4:] == bytes.fromhex('00bf00bf00bf')
        id_start = 0x10089e40 if borrowed else 0x10089e34
        assert branch_target(0x10082288,*struct.unpack('<HH',patch[:4]),include_tail=True) == id_start
        # Last wide branch in the 40-byte fragment resumes at unchanged stock
        # collision checks; literal/padding follow it.
        fragment = reader[id_start - 0x10089930:]
        targets = [branch_target(id_start+i,*struct.unpack_from('<HH',fragment,i),include_tail=True)
                   for i in range(0,len(fragment)-3,2)]
        assert 0x10082292 in targets
