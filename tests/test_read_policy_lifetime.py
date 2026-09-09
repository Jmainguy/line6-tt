import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_actual_c_policy_revocation_blocks_stale_submission(tmp_path):
    binary = tmp_path / 'revoke'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'),
                    str(ROOT / 'tests/read_policy_lifetime_test.c'), '-o', str(binary)],
                   check=True)
    subprocess.run([str(binary)], check=True, timeout=5)
