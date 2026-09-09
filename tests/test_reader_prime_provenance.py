"""Pinned submission boundaries and counterexamples; no live DMA proof."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_both_wrappers_build_before_prime_and_return_after_prime():
    raw=stock_bytes()
    for call in (0x10011f6c,0x10011fec):
        assert branch_target(call,*struct.unpack('<HH',raw(call,4)))==0x10011a74
    # Both retain context in r5, endpoint encoding in r4, and bitmask in r6.
    for address in (0x10011f68,0x10011fe8):
        assert raw(address,4)==bytes.fromhex('0c460546')
    for address in (0x10011f8a,0x10012000):
        assert raw(address,8)==bytes.fromhex('46ea0202c3f8b021')
    for address in (0x10011fac,0x10012024):
        assert raw(address,4)==struct.pack('<I',0x40006000)
    # Completion can interrupt after the PRIME store but before wrapper
    # return, including while these unbounded waits are polling that bit.
    for address in (0x10011fa0,0x10012016):
        assert raw(address,8)==bytes.fromhex('d3f8b0311e42fad1')
    for address in (0x10011fa8,0x1001201e):
        assert raw(address,4)==bytes.fromhex('3846f8bd')
    # OUT count is recorded before PRIME, but neither wrapper passes a
    # generation or unique submission identity to the completion callback.
    assert raw(0x10011f76,10)==bytes.fromhex('04f00f034c3345f82300')
    assert raw(0x100120da,10)==bytes.fromhex('d2f8b0000221126f9847')
    assert raw(0x1001211e,6)==bytes.fromhex('0321526f9847')


def test_completion_time_epoch_cannot_identify_submission():
    # An old descriptor completion sampled after new SETUP looks current if
    # tagged with the IRQ-time epoch. The submission-time epoch exposes it.
    submitted_epoch=7
    current_epoch=8
    irq_tag=current_epoch
    assert irq_tag==current_epoch
    assert submitted_epoch!=current_epoch
    # A single generation is still insufficient: multiple packets/status
    # transfers can be submitted without a new SETUP advancing the epoch.
    old_submission=(7,100)
    next_submission=(7,101)
    assert old_submission[0]==next_submission[0]
    assert old_submission!=next_submission


def test_ownership_must_publish_before_prime_not_after_return():
    owner=None
    hardware_active=True  # PRIME already written by stock wrapper
    completion_seen=hardware_active
    assert completion_seen and owner is None
    owner=(7,100)  # recording identity on wrapper return is too late
    assert owner is not None
    # Conversely, capturing only at entry does not protect the builder-to-
    # PRIME window: a reset/SETUP there can invalidate that identity.
    entry_epoch=7
    built_for_epoch=entry_epoch
    current_epoch=8
    assert built_for_epoch!=current_epoch
    # Required contract: revalidate the entry identity, publish ownership and
    # issue PRIME within common exclusion; don't hold it over stock polling.
    may_prime=(built_for_epoch==current_epoch)
    assert not may_prime
