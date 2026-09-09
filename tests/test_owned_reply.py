import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_actual_c_reply_router(tmp_path):
    binary = tmp_path / 'reply-router'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'), str(ROOT / 'tests/owned_reply_test.c'),
                    '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True, timeout=5)
