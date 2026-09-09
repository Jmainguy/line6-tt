"""Pinned EP0 NAK event producers and stall-clear event consumers."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_ep0_nak_events_are_not_completion_events():
    raw=stock_bytes()
    # USBSTS NAKI bit16, then ENDPTNAK & ENDPTNAKEN.
    assert raw(0x100123a0,4)==bytes.fromhex('13f4803f')
    assert raw(0x100123aa,10)==bytes.fromhex('d3f87821d3f87c311340')
    # RX bit0 invokes the EP0 OUT callback with event4.
    assert raw(0x100123c0,4)==bytes.fromhex('13f0010f')
    assert raw(0x100123c8,14)==bytes.fromhex('136c23b1d2f8b0000421126f9847')
    # TX bit16 invokes the EP0 IN callback with event5.
    assert raw(0x100123d8,4)==bytes.fromhex('13f4803f')
    assert raw(0x100123e0,14)==bytes.fromhex('536c23b1d2f8b0000521526f9847')
    # All sampled NAK bits are acknowledged regardless of callback results.
    assert raw(0x100124ee,10)==bytes.fromhex('009a2c4bc3f878219ce5')
    assert raw(0x100125a4,4)==struct.pack('<I',0x40006000)
    # Event5's table entry jumps straight to normal mailbox release.
    offset=struct.unpack('<H',raw(0x1001282a,2))[0]
    assert 0x10012822+2*offset==0x10012f64


def test_events_six_seven_clear_directional_stall():
    raw=stock_bytes()
    assert raw(0x10012f56,10)==bytes.fromhex('2046002101e020468021')
    assert branch_target(0x10012f60,*struct.unpack('<HH',raw(0x10012f60,4)))==0x10011eb8
    # Clear stall bit0 (RX) or bit16 (TX); retain the stock extra writes
    # to bit6/22 exactly. Do not infer their meaning for EP0 from EP1+ docs.
    assert raw(0x10011eb8,38)==bytes.fromhex(
        '094b01f00f0211f0800f53f8221015bf21f4803121f0010141f4800141f0400143f822107047')
    assert raw(0x10011ee0,4)==struct.pack('<I',0x400061c0)
