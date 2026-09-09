import subprocess
import pytest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('source',['reader_submission_test.c','reader_submission_observe_test.c',
                                   'reader_completion_test.c','reader_completion_post_test.c',
                                   'reader_flush_test.c','reader_owned_flush_test.c',
                                   'reader_flush_completion_test.c','reader_completion_ack_test.c',
                                   'reader_flush_capture_test.c'])
def test_submission_ownership(tmp_path,source):
    exe=tmp_path/'submission'
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                    '-fsanitize=undefined','-fsanitize-undefined-trap-on-error',
                    '-I',str(ROOT/'firmware'),str(ROOT/'tests'/source),
                    '-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=5)
