"""Stock callback-table layout; not a proof of all runtime table writers."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_endpoint_registration_slot_and_user_argument():
    raw=stock_bytes()
    # Index is 2*(endpoint&15)+(direction bit7 != 0).
    assert raw(0x10013078,18)==bytes.fromhex('034600f00f00400013f0800f18bf01307047')
    assert branch_target(0x10013126,*struct.unpack('<HH',raw(0x10013126,4)))==0x10013078
    # Accept indices 0..11; slot +40+4*index and user slot +70+4*index.
    assert raw(0x1001312a,28)==bytes.fromhex(
        '0b280ad8d4f8503100f1100243f82250d4f850311c3043f8206070bd')
    # EP0 directions both register 126c5 with user argument r4=0.
    assert raw(0x10013004,2)==bytes.fromhex('0024')
    assert raw(0x10013032,24)==bytes.fromhex(
        '284621460e4a234600f06ff8284680210b4a234600f069f8')
    assert raw(0x10013070,4)==struct.pack('<I',0x100126c5)
    for endpoint in range(256):
        index=2*(endpoint&15)+bool(endpoint&128)
        accepted=index<=11
        assert accepted==((endpoint&15)<=5)
        if accepted:
            callback=0x40+4*index
            argument=0x70+4*index
            assert 0x40<=callback<=0x6c and argument-callback==0x30
            if (endpoint&15)==0:
                assert (callback,argument)==((0x44,0x74) if endpoint&128 else (0x40,0x70))
    # Exported endpoint-control entry tail-forwards to register operations,
    # not directly to the task mailbox callback.
    assert branch_target(0x1001321c,*struct.unpack('<HH',raw(0x1001321c,4)),include_tail=True)==0x100125d4
