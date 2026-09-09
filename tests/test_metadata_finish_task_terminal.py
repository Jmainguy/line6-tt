"""Real private cleanup and its terminal; loop/fault remain observation stops."""
import pytest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_metadata_transfer_finish_arm import build_finish, execute_finish


@pytest.fixture(scope='module')
def terminal_code(tmp_path_factory):
    return build_finish(tmp_path_factory.mktemp('finish-terminal'),private=True,terminal=True)


@pytest.mark.parametrize('stack_offset',[0,4])
@pytest.mark.parametrize('fault',[None,'proof','mask','task','writer','cancel','epoch','event','out',
    'basepri','faultmask','unprivileged','context','in','in_error','out_error',
    'setup','prime_in','prime_out','flush_in','flush_out','active_in','active_out',
    'complete_in','complete_out','private_serial','private_epoch','private_code'])
def test_cleanup_terminal(terminal_code,fault,stack_offset):
    execute_finish(terminal_code,fault,private=True,terminal=True,stack_offset=stack_offset)
