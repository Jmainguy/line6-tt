"""Combined fit with exact baseline preservation; no new hook activation."""
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_cancel_combined import combined
from test_reader_submission_arm import build


def test_submission_combined(tmp_path):
    baseline=combined('--with-event-pump')
    one,two=combined('--with-submission'),combined('--with-submission')
    standalone=build(tmp_path/'standalone')
    for path in baseline.glob('*.bin'):
        assert path.read_bytes()==(one/path.name).read_bytes(),path.name
    for path in one.glob('*.bin'):
        assert path.read_bytes()==(two/path.name).read_bytes(),path.name
    assert (one/'submission-code.bin').read_bytes()==(standalone/'probe').read_bytes()
    assert len((one/'submission-code.bin').read_bytes())==516
    assert (one/'submission-state.bin').read_bytes()==bytes(32)
    layout=(one/'ahb-layout.txt').read_text()
    assert re.search(r'\.submission_code\s+PROGBITS\s+20003aa8\s+\w+\s+000204',layout)
    assert re.search(r'\.submission_state\s+PROGBITS\s+20003cac\s+\w+\s+000020',layout)
    for name in ('tt_event_epoch','tt_submission_epoch'):
        assert re.search(r'200023e8\s+0\s+NOTYPE\s+GLOBAL.*'+name,layout)
    assert re.search(r'200023e8\s+4\s+OBJECT\s+LOCAL.*epoch',layout)
    assert 'There are no relocations' in layout
    assert not re.search(r'GLOBAL.*\bUND\b',layout)
    assert 0x20004000-0x20003ccc==820
