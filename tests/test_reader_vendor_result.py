import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_stock_callback_result_translation(tmp_path):
    exe=tmp_path/'vendor'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/reader_vendor_result_test.c'),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
