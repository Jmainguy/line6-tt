"""Stock-backed counterexamples to naive cancellation scheduling hooks.

These models expose lost/replayed events, not a replacement USB scheduler.
"""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_stock_completion_ack_does_not_depend_on_enqueue_success():
    raw = stock_bytes()
    # Busy mailbox: reject without recording an event or signaling semaphore.
    assert raw(0x100126c4, 30) == bytes.fromhex(
        '10b5074b1a6842b9064a0124116006481c6071f0cafe204610bd002010bd')
    assert raw(0x100126e4, 12) == struct.pack('<III', 0x10004b68, 0x10004b58, 0x10004b60)
    # OUT completion: callback returns in r0, but next instructions load the
    # USB register base, set bit 0 and acknowledge completion without testing r0.
    assert raw(0x100120de, 14) == bytes.fromhex('0221126f9847864b0122c3f8bc21')
    assert raw(0x10012300, 4) == struct.pack('<I', 0x40006000)
    # IN completion has the same unconditional acknowledgement (bit 16).
    assert raw(0x1001211e, 16) == bytes.fromhex('0321526f9847764b4ff48032c3f8bc21')
    # Event selector survives dispatch; only busy is cleared at task tail.
    assert raw(0x10012f64, 12) == bytes.fromhex('014b00221a604fe4684b0010')
    assert raw(0x10012812, 8) == bytes.fromhex('a24b1b68013b062b')
    assert raw(0x10012a9c, 4) == struct.pack('<I', 0x10004b58)
    assert branch_target(0x1001280e, *struct.unpack('<HH', raw(0x1001280e, 4))) == 0x1008446a


class Mailbox:
    def __init__(self):
        self.busy = False
        self.event = None
        self.signals = 0
        self.acknowledged = []

    def callback(self, event):
        if self.busy:
            return False
        self.event = event
        self.busy = True
        self.signals += 1
        return True

    def completion_irq(self, event):
        accepted = self.callback(event)
        self.acknowledged.append(event)
        return accepted

    def consume(self):
        assert self.signals
        self.signals -= 1
        return self.event

    def tail(self):
        self.busy = False


def test_sleep_inside_dispatch_loses_completion_notification():
    for current in range(1, 8):
        for incoming in (2, 3):
            m = Mailbox()
            assert m.callback(current)
            assert m.consume() == current
            # Cancellation sleeps without reaching task tail: busy stays set.
            assert not m.completion_irq(incoming)
            m.tail()
            assert m.acknowledged == [incoming]
            assert m.signals == 0  # no queued notification to re-enter task
            assert m.event == current  # incoming selector was not retained


def test_sleep_in_place_of_wait_replays_old_selector():
    for previous in range(1, 8):
        m = Mailbox()
        assert m.callback(previous)
        assert m.consume() == previous
        m.tail()
        # Replacing only BL wait with sleep, then falling through to 12812,
        # consumes no event yet reads exactly the already-dispatched selector.
        assert m.signals == 0 and m.event == previous


def test_releasing_busy_early_needs_distinct_pending_event_ownership():
    for current in range(1, 8):
        for incoming in range(1, 8):
            m = Mailbox()
            assert m.callback(current)
            assert m.consume() == current
            m.tail()  # proposed early release before cancellation finishes
            assert m.callback(incoming)
            # Finishing old dispatch and running its original tail again
            # would clear the busy bit owned by the newly queued event.
            m.tail()
            assert m.signals == 1 and not m.busy
            assert m.callback(8)  # another event can now overwrite the slot
            assert m.event == 8 and m.signals == 2
