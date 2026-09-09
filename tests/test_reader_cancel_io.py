import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_bounded_cancel_io(tmp_path):
    exe=tmp_path/'cancel-io'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/reader_cancel_io_test.c'),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
