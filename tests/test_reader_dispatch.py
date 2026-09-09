import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_bounded_reader_dispatch(tmp_path):
    exe=tmp_path/'dispatch'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/reader_dispatch_test.c'),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
