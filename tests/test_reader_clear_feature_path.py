"""Standard feature handling uses direct halt operations, not events 6/7."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_standard_feature_handler_direct_halt_path():
    raw=stock_bytes()
    # Common feature helper receives false/true from the two request paths.
    assert raw(0x1001291c,10)==bytes.fromhex('2046002101e020460121')
    assert branch_target(0x10012926,*struct.unpack('<HH',raw(0x10012926,4)))==0x100126f0
    # Endpoint recipient, configured device and nonzero endpoint required.
    assert raw(0x10012706,4)==bytes.fromhex('022b23d0')
    assert raw(0x10012772,12)==bytes.fromhex('94f826300bb311f00f0f1ed0')
    # Endpoint must be enabled and feature selector must be zero (halt).
    assert raw(0x1001277e,16)==bytes.fromhex('d4f8b4301d421ad0b4f82a319bb2d3b9')
    assert raw(0x1001278e,4)==bytes.fromhex('36b12046')
    assert branch_target(0x10012792,*struct.unpack('<HH',raw(0x10012792,4)))==0x10011e94
    # Clear path checks context+b0; otherwise directly clears endpoint stall.
    assert raw(0x1001279e,10)==bytes.fromhex('d4f8b0301d4208d12046')
    assert branch_target(0x100127a8,*struct.unpack('<HH',raw(0x100127a8,4)))==0x10011eb8
    assert raw(0x100127ac,16)==bytes.fromhex('d4f8ac3023ea0505c4f8ac5001230193')
