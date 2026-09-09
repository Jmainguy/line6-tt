"""Execute combined callers with their real separately placed validator.

Optional prebuilt directory avoids rebuilding during local diagnosis. Normal
test invocation builds the opt-in shared variant from current sources.
"""
import importlib
import os
from pathlib import Path
import subprocess
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
import test_metadata_lifecycle_combined as suite

@pytest.fixture(scope='module')
def shared_build():
    supplied=os.environ.get('TT_SHARED_LIFECYCLE_BUILD')
    directory=Path(supplied) if supplied else combined('--with-spifi-metadata-lifecycle-shared')
    symbols=subprocess.check_output(['llvm-nm',str(directory/'ahb-state.elf')],text=True)
    assert '1402db50 T tt_submission_valid' in symbols
    assert len((directory/'shared-submission.bin').read_bytes())==76
    return directory

@pytest.mark.parametrize('name',[
    'test_combined_linked_completion_execution','test_combined_linked_retirement_execution',
    'test_combined_linked_takeover','test_combined_linked_out_status',
    'test_combined_out_submission_to_poll','test_combined_finish'])
def test_shared_callers(shared_build,monkeypatch,name):
    shared=(shared_build/'shared-submission.bin').read_bytes()
    extra={0x1402db50:shared}
    if (shared_build/'shared-flush.bin').exists():
        extra[0x1402e180]=(shared_build/'shared-flush.bin').read_bytes()
    if (shared_build/'shared-controller.bin').exists():
        extra[0x1402f700]=(shared_build/'shared-controller.bin').read_bytes()
    completion=suite.execute_completion
    monkeypatch.setattr(suite,'execute_completion',lambda *a,**kw:completion(*a,**kw,shared_validator=True))
    # Existing scenarios load exact caller sections. Extend only their code
    # mappings with the separately linked real helper; never intercept calls.
    modules=['test_metadata_completion_arm','test_metadata_cancel_retire_arm',
        'test_metadata_takeover_arm','test_metadata_takeover_drain_arm',
        'test_metadata_out_status_arm','test_metadata_out_poll_arm',
        'test_metadata_transfer_finish_arm']
    for name_module in modules:
        module=importlib.import_module(name_module)
        original=module.Uc
        def factory(*args,_original=original,**kwargs):
            uc=_original(*args,**kwargs)
            start=uc.emu_start
            loaded=False
            def execute(*arguments,**options):
                nonlocal loaded
                if not loaded:
                    for address,data in extra.items():
                        if not any(a<=address and b>=address+len(data)-1 for a,b,_ in uc.mem_regions()):
                            uc.mem_map(address&~0xfff,0x1000)
                        uc.mem_write(address,data)
                    loaded=True
                return start(*arguments,**options)
            uc.emu_start=execute
            return uc
        monkeypatch.setattr(module,'Uc',factory)
    getattr(suite,name)((None,shared_build,shared_build))
