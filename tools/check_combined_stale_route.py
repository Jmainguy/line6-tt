"""Execute linked stale software handler with existing bounded event fixtures."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_reader_stale_software_route import test_stale_software_retirement


def check(folder):
    elf=folder/'ahb-state.elf'
    symbols={v[2]:int(v[0],16)&~1 for line in subprocess.check_output(
        ['llvm-nm',str(elf)],text=True).splitlines() if len(v:=line.split())==3}
    assert symbols['tt_reader_task_stale']!=0x10001080
    assert not subprocess.check_output(['llvm-nm','--undefined-only',str(elf)])
    with tempfile.TemporaryDirectory(prefix='tt-stale-check-') as temp:
        chunks={}
        for section,symbol in (('task_stale_route','tt_reader_task_stale'),('stale_software_guard','tt_stale_software_guard')):
            output=Path(temp)/section
            subprocess.run(['llvm-objcopy','--dump-section',f'.{section}={output}',str(elf)],check=True)
            chunks[symbols[symbol]]=output.read_bytes()
        layout=tuple(symbols[name] for name in ('tt_probe_events','tt_event_epoch','tt_reader_task_stale',
                                               'tt_reader_task_loop_route','tt_reader_task_fault'))
        for event in range(1,8):
            for fault in (None,'current','future','epoch_zero','epoch_saturated','serial','wrong_task','masked'):
                test_stale_software_retirement(chunks,event,fault,layout)
    return 56


if __name__=='__main__':
    print(f'{check(Path(sys.argv[1]))} combined stale-event cases passed; no hardware access')
