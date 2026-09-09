"""Static stock wake mechanism evidence; no live timebase/latency claim."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_systick_and_usb_wait_are_distinct():
    raw=stock_bytes()
    # Relocated vector table's SysTick entry points to the tick updater.
    assert raw(0x10008f3c,4)==struct.pack('<I',0x100168f5)
    assert raw(0x10009438,6)==bytes.fromhex('014b18687047')
    assert raw(0x10009440,4)==struct.pack('<I',0x10000008)
    assert raw(0x10016990,4)==struct.pack('<I',0x10000008)
    # Updater increments 64-bit count by one, with carry, stores at +08/+0c.
    assert raw(0x10016914,4)==bytes.fromhex('01200021')
    assert raw(0x1001691a,6)==bytes.fromhex('dce900231218')
    assert raw(0x10016924,4)==bytes.fromhex('43eb0103')
    assert raw(0x10016930,4)==bytes.fromhex('cce90023')
    # USB wait passes only the semaphore, and tail-calls untimed wait.
    assert branch_target(0x1008446a,*struct.unpack('<HH',raw(0x1008446a,4)),include_tail=True)==0x1001657a
    assert raw(0x1001659e,12)==bytes.fromhex('86603846fff73cfff2f765fe')


def test_stock_timed_sleep_wakeup_contract():
    raw=stock_bytes()
    # Delay marks current task wait-object=-2, sets deadline, clears READY.
    assert raw(0x100168c8,8)==bytes.fromhex('6ff0010383600446')
    assert raw(0x100168d4,18)==bytes.fromhex('2369451923f00203304625622361fff79cfd')
    assert branch_target(0x100168ea,*struct.unpack('<HH',raw(0x100168ea,4)),include_tail=True)==0x1000929c
    # Tick service recognizes -2 and wakes only once signed deadline-now<=0.
    assert raw(0x10016944,8)==bytes.fromhex('a36813f1020ff9d1')
    assert raw(0x10016950,8)==bytes.fromhex('236a1b1a002bf3dc')
    assert raw(0x10016958,12)==bytes.fromhex('2369002243f00203a2602361')
    # Verified multiplier/shift maps argument 1 to one raw scheduler tick.
    assert raw(0x100168f0,4)==struct.pack('<I',0xcccccccd)
    assert raw(0x100168b0,10)==bytes.fromhex('00f10905a3fb0525ed08')
    assert (((1+9)*0xcccccccd)>>35)==1
    for start in (0,1,0x7fffffff,0xfffffffe,0xffffffff):
        deadline=(start+1)&0xffffffff
        for elapsed in (0,1,2):
            delta=(deadline-((start+elapsed)&0xffffffff))&0xffffffff
            signed_delta=delta if delta<0x80000000 else delta-0x100000000
            assert (signed_delta<=0)==(elapsed>=1)
