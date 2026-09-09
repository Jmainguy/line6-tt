import subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]


def test_actual_c_prepare_policy_transaction(tmp_path):
    binary = tmp_path / 'prepare'
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'), str(ROOT / 'tests/read_prepare_policy_test.c'),
                    '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=5)
