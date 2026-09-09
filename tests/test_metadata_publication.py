import subprocess
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('boot_epoch',[0,1])
def test_metadata_publication_lifetime(tmp_path,boot_epoch):
    exe=tmp_path/'publication'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
        '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
        f'-DTT_SETUP_BOOT_EPOCH={boot_epoch}', '-I',str(ROOT/'firmware'),
        str(ROOT/'tests/metadata_publication_test.c'),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
