import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


def test_exact_usb_layout(tmp_path):
    exe=tmp_path/'layout'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests/reader_usb_layout_test.c'),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
