import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_actual_c_partition_policy(tmp_path):
    binary = tmp_path / 'id-policy'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'),
                    str(ROOT / 'tests/request_id_partition_test.c'), '-o', str(binary)],
                   check=True)
    subprocess.run([str(binary)], check=True, timeout=5)
