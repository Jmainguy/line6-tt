import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_actual_c_frame_admission(tmp_path):
    binary = tmp_path / 'frame-admission'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT / 'firmware'),
                    str(ROOT / 'tests/frame_admission_test.c'), '-o', str(binary)],
                   check=True)
    subprocess.run([str(binary)], check=True, timeout=5)
