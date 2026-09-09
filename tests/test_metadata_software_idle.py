import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_software_idle_veto(tmp_path):
    exe=tmp_path/'idle'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
        '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
        str(ROOT/'tests/metadata_software_idle_test.c'),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
