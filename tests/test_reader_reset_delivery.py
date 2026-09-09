"""Reset is synchronous IRQ delivery, not event 4 in the USB task mailbox."""
import struct
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def target(raw, address, tail=False):
    return branch_target(address, *struct.unpack('<HH', raw(address, 4)), include_tail=tail)


def test_reset_callback_registration_and_synchronous_delivery():
    raw = stock_bytes()
    # USB task constructor installs 126a1 in callback table slot +4.
    assert raw(0x1001304a, 8) == bytes.fromhex('2846094900f034f8')
    assert raw(0x10013074, 4) == struct.pack('<I', 0x100126a1)
    assert target(raw, 0x1001304e) == 0x100130ba
    assert raw(0x100130ba, 8) == bytes.fromhex('d0f8503159607047')
    # IRQ reset status bit 0x40 takes this branch; controller reset precedes
    # the callback loaded from exactly slot +4. No mailbox call in between.
    assert raw(0x10012578, 6) == bytes.fromhex('13f0400f14d1')
    assert raw(0x100125ac, 10) == bytes.fromhex('4022d5f8b000c3f84421')
    assert target(raw, 0x100125b6) == 0x10011914
    assert raw(0x100125ba, 14) == bytes.fromhex('6b68002b3ff4d6aed5f8b0009847')
    # Reset callback synchronously resets context fields and tail-dispatches
    # client phase 14, not mailbox event 4.
    assert raw(0x100126a0, 32) == bytes.fromhex(
        '012202854ff00111002280f8272080f82620c0f8b4100e21c0f8ac20c0f8b020')
    assert target(raw, 0x100126c0, tail=True) == 0x10012656


def test_mailbox_event_four_is_transfer_phase_four_not_reset():
    raw = stock_bytes()
    # TBH table uses PC=12822 plus twice its halfword offset.
    table = struct.unpack('<7H', raw(0x10012822, 14))
    destinations = [0x10012822+2*offset for offset in table]
    assert destinations == [0x10012830, 0x10012e70, 0x10012ef2,
                            0x10012e1c, 0x10012f64, 0x10012f56, 0x10012f5c]
    assert raw(0x10012e1c, 8) == bytes.fromhex('04212046fff719fc')
    assert target(raw, 0x10012e20) == 0x10012656
    assert raw(0x10012e3a, 8) == bytes.fromhex('2046042198470590')
    # If callbacks do not handle it, phase four primes the OUT transfer.
    assert target(raw, 0x10012e6a) == 0x10011f58
