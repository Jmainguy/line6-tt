"""Assemble a real lower-hook branch; no firmware hook is installed."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined

ROOT = Path(__file__).resolve().parents[1]
BRANCH = 0x10089fb0
LEGACY = 0x10017342


@pytest.fixture(scope='module')
def claim_branch(tmp_path_factory):
    directory = tmp_path_factory.mktemp('metadata-claim')
    def build(name):
        obj, elf, binary = [directory/(name+suffix) for suffix in ('.o', '.elf', '.bin')]
        subprocess.run(['clang', '--target=armv7m-none-eabi', '-mcpu=cortex-m3',
            '-mthumb', '-c', str(ROOT/'tests/flash_metadata_claim_branch.S'),
            '-o', str(obj)], check=True)
        subprocess.run(['ld.lld', '--fatal-warnings', '-T',
            str(ROOT/'tests/flash-metadata-claim-branch.ld'), str(obj), '-o', str(elf)], check=True)
        subprocess.run(['llvm-objcopy', '--dump-section', f'.branch={binary}', str(elf)], check=True)
        return binary.read_bytes()
    first = build('one')
    assert first == build('two')
    assert len(first) == 20
    # Target is not chosen from an old build log: check fresh combined bytes.
    linked = combined('--with-ram-metadata-branch')
    near = (linked/'ahb-code.bin').read_bytes()
    assert near[LEGACY-0x1001731c:LEGACY-0x1001731c+10] == bytes.fromhex('0098019942463b4620b5')
    actual = (linked/'metadata-branch.bin').read_bytes()
    assert actual == first
    return actual


def test_branch_build(claim_branch):
    assert len(claim_branch) == 20
