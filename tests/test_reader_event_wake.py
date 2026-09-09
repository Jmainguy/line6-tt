"""Pinned binary wake latch plus bounded queue/wait interleaving models."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_usb_semaphore_is_binary_not_event_count():
    raw=stock_bytes()
    # Constructor passes r1=0, r2=1 to the argument-swapping wrapper.
    assert raw(0x10013004, 16)==bytes.fromhex('0024012205461c601448214671f026fa')
    assert raw(0x10013060, 4)==struct.pack('<I',0x10004b60)
    assert raw(0x10084460, 6)==bytes.fromhex('0b4611461a46')
    assert branch_target(0x10084466,*struct.unpack('<HH',raw(0x10084466,4)),include_tail=True)==0x10016564
    # Callee stores max=r1=1 and count=min(max,r2=0).
    assert raw(0x10016564, 22)==bytes.fromhex('002908bf6ff001014160914294bf0160026000207047')
    # No waiter: signal increments and saturates to configured max.
    assert raw(0x1001660c, 16)==bytes.fromhex('2a686b6801329a422a60304688bf2b60')
    # Waiter: signal clears wait object and sets READY without adding count.
    assert raw(0x100165e2, 18)==bytes.fromhex('a268aa420bd1a3602369304643f002032361')
    # Wait tests count while masked, otherwise publishes semaphore wait object
    # before restoring the mask. A nonzero count is consumed once.
    assert raw(0x10016586, 10)==bytes.fromhex('fff742ff356807469db9')
    assert raw(0x10016598, 14)==bytes.fromhex('23f00203036186603846fff73cff')
    assert raw(0x100165b8, 8)==bytes.fromhex('013d3560fff72fff')


class Wake:
    def __init__(self):
        self.count=0
        self.waiting=False
    def signal(self):
        if self.waiting:
            self.waiting=False
        else:
            self.count=1
    def wait(self):
        if self.count:
            self.count=0
        else:
            self.waiting=True


def test_queue_is_source_of_truth_after_coalesced_wake():
    for burst in range(1,9):
        wake=Wake()
        queue=[]
        for event in range(burst):
            queue.append(event)
            wake.signal()
        assert wake.count==1
        # Consume wake once, then drain queue, never wait for each event.
        wake.wait()
        delivered=[]
        while queue:
            delivered.append(queue.pop(0))
        assert delivered==list(range(burst)) and not wake.waiting
        wake.wait()
        assert wake.waiting


def test_arrival_between_empty_check_and_wait_is_latched():
    for arrival_point in ('before_check','after_check','after_wait'):
        wake=Wake()
        queue=[]
        def arrive():
            queue.append(2)
            wake.signal()
        if arrival_point=='before_check': arrive()
        if not queue:
            if arrival_point=='after_check': arrive()
            wake.wait()
            if arrival_point=='after_wait': arrive()
        assert queue==[2] and not wake.waiting
        assert queue.pop(0)==2


def test_redundant_wake_cannot_authorize_dispatch():
    wake=Wake()
    wake.signal()
    # Queue was drained without consuming the coalesced signal; an empty
    # check then wait returns immediately, requiring another queue check.
    wake.wait()
    assert not wake.waiting and wake.count==0
    queue=[]
    assert not queue  # no selector may be dispatched on this wake alone
    wake.wait()
    assert wake.waiting
