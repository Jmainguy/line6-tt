"""Offline linkage only: no board execution, loader or ownership proof."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_repeatable_far_call_and_packaged_state():
    builds = []
    for _ in range(2):
        result = subprocess.run(['bash', str(ROOT / 'tools/build_ahb_link_probe.sh')],
                                check=True, text=True, capture_output=True)
        build = Path(result.stdout.split('Offline link probe: ')[1].strip())
        builds.append(build)
    first, second = builds
    for filename in ('entry.bin', 'extension.bin'):
        assert (first / filename).read_bytes() == (second / filename).read_bytes()
    entry = (first / 'entry.bin').read_bytes()
    extension = (first / 'extension.bin').read_bytes()
    # Near BL -> long thunk; MOVW/MOVT r12,0x200020a5; BX r12.
    # Bit zero retains Thumb state. R12 is caller-saved; LR survives the thunk.
    assert entry == bytes.fromhex(
        '10 b5 00 f0 01 f8 10 bd 42 f2 a5 0c c2 f2 00 0c 60 47')
    layout = (first / 'layout.txt').read_text()
    assert 'There are no relocations in this file.' in layout
    state = re.search(r'\b([0-9a-f]{8})\s+28\s+OBJECT\s+GLOBAL\s+DEFAULT\s+2\s+tt_probe_state', layout)
    assert state
    offset = int(state.group(1), 16) - 0x200020A4
    assert offset >= 0 and offset + 28 <= len(extension)
    assert extension[offset:offset + 28] == bytes(28)
    assert len(extension) == 268
    assert 0x200020A4 + len(extension) <= 0x20004000
    assert re.search(r'\.extension\s+PROGBITS\s+200020a4', layout)
    assert not re.search(r'\.(?:bss|data)\s+NOBITS', layout)
