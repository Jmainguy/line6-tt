import subprocess
import pytest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('source,flags',[
    ('reader_setup_epoch_test.c',[]),
    ('reader_boot_epoch_test.c',['-DTT_SETUP_BOOT_EPOCH=1']),
])
def test_setup_identity_survives_mailbox_loss(tmp_path,source,flags):
    exe=tmp_path/'epoch'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    *flags,'-I',str(ROOT/'firmware'),str(ROOT/'tests'/source),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
