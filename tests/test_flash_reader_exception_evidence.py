"""Pinned stock exception/privilege evidence, not fault-injection acceptance."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_vector_install_nmi_and_fault_destination():
    raw = stock_bytes()
    assert raw(0x10009044, 6) == bytes.fromhex('124813490160')
    assert struct.unpack('<II', raw(0x10009090, 8)) == (0xe000ed08, 0x10008f00)
    assert struct.unpack('<II', raw(0x10008f08, 8)) == (0x100090c1, 0x10016995)
    assert raw(0x100090c0, 2) == bytes.fromhex('7047')
    assert raw(0x10016994, 24) == bytes.fromhex(
        '1ef0040f0cbfeff30880eff309808169004a104795000810')
    assert raw(0x100800de, 2) == bytes.fromhex('fee7')
    for address, target in [(0x100800c0, 0x1000ed54),
                            (0x100800cc, 0x1000ed54),
                            (0x100800d4, 0x1000ed54),
                            (0x100800da, 0x1000eda4)]:
        assert branch_target(address, *struct.unpack('<HH', raw(address, 4))) == target


def test_fault_output_gpio_tables_and_task_privilege():
    raw = stock_bytes()
    assert struct.unpack('<16I', raw(0x1000e308, 64)) == tuple(
        list(range(0x400f6200, 0x400f6220, 4)) +
        list(range(0x400f6280, 0x400f62a0, 4)))
    # CONTROL=2 selects PSP but leaves nPRIV clear at scheduler startup.
    assert raw(0x10009100, 8) == bytes.fromhex('4ff0020181f31488')
    # Cached mode is cleared only AFTER the reset/status wait. Its old value
    # alone cannot exclude preemption partway through that transition.
    assert raw(0x10010a90, 2) == bytes.fromhex('1a60')
    assert raw(0x10010a9c, 6) == bytes.fromhex('002380f82030')
