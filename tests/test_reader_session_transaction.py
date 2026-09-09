import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reader_session_transaction(tmp_path):
    executable = tmp_path / 'session-transaction'
    subprocess.run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=undefined', '-fsanitize-undefined-trap-on-error',
                    '-I', str(ROOT/'firmware'),
                    str(ROOT/'tests/reader_session_transaction_test.c'),
                    '-o', str(executable)], check=True)
    subprocess.run([str(executable)], check=True, timeout=5)
