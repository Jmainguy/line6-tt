"""Stock byte pins and conditional arithmetic, not live USB completion proof."""
import hashlib
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def test_stock_out_completion_and_vendor_length_reset():
    image=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(image).hexdigest()==STOCK_SHA
    elements=parse_primary_elements(image)
    def raw(address,length):
        element=next(e for e in elements if e.destination<=address and address+length<=e.runtime_end)
        offset=element.file_offset_for_runtime(address)
        return image[offset:offset+length]
    # Normal context is loaded into r4 then forwarded to USB constructor.
    assert raw(0x1000bafc,4)==bytes.fromhex('c4590010')
    assert raw(0x1000ba8e,2)==bytes.fromhex('1b4c')
    assert raw(0x1000ba96,12)==bytes.fromhex('20461b4b1c49009507f064fb')
    # Constructor pins descriptor and queue-head bases into context+148/+14c.
    assert raw(0x10011ba8,14)==bytes.fromhex('234b2449c4f84831234bc4f84c31')
    assert raw(0x10011c38,4)==bytes.fromhex('00d00020')
    assert raw(0x10011c40,4)==bytes.fromhex('00c80020')
    # Endpoint index = 2*(endpoint&15) + direction, so EP0 OUT index is zero.
    assert raw(0x100118e4,18)==bytes.fromhex('034600f00f00400013f0800f18bf01307047')
    # Decrement the 16-bit remaining count, gate phase-2 dispatch on zero.
    assert raw(0x10012e96,18)==bytes.fromhex('b4f81c31181a80b2a4f81c0100285ed12046')
    assert raw(0x10012ea8,6)==bytes.fromhex('0221fff7d4fb')
    # The vendor adapter resets the "actual" length pointer from wLength.
    assert raw(0x10012faa,12)==bytes.fromhex('b0f82e2100f12a03a0f81c21')
    # Phase 2 restores ctx+118 to ctx+2a before calling the client;
    # its actual pointer is ctx+11c, not the descriptor's residual counter.
    assert raw(0x10012fba,10)==bytes.fromhex('c0f81831946b00f58e72')
    # Phase 1 always passes ctx+6a (including OUT setup) and ctx+124.
    assert raw(0x10012fce,8)==bytes.fromhex('00f16a03a0f82421')
    assert raw(0x10012fda,10)==bytes.fromhex('c0f82031946b00f59272')
    # Transfer count = programmed count - dTD token residual[30:16].
    assert raw(0x10011fcc,10)==bytes.fromhex('54f82500c3f30e43c01a')
    # Descriptor builder preserves caller length in r11, clamps to 0x4000,
    # stores the same value in token[30:16], and returns it in r0.
    assert raw(0x10011a80,2)==bytes.fromhex('9b46')
    assert raw(0x10011ac2,18)==bytes.fromhex('bbf5804f34bf58464ff4804060f31e436b60')
    # OUT wrapper saves returned programmed count at context+(endpoint+0x4c)*4.
    assert raw(0x10011f76,10)==bytes.fromhex('04f00f034c3345f82300')
    # Vendor receive setup resets destination and remaining count from wLength.
    assert raw(0x10012f82,18)==bytes.fromhex('b0f82e3100f12a029bb2c0f81821a0f81c31')
    # Main vendor fall-through failure: anything other than 1 stalls IN EP0.
    assert raw(0x10012ecc,4)==bytes.fromhex('012803d1')
    assert raw(0x10012eda,6)==bytes.fromhex('8021fef7daff')
    # Phase-1 final stock success check also requires exact 1, else stall.
    assert raw(0x10012e04,16)==bytes.fromhex('049b012b00f0ac8020468021fff740f8')
    # Vendor phase 4 performs receive priming itself, never calls the client.
    assert raw(0x10012f9e,8)==bytes.fromhex('fef7dbff01202be0')
    # Only phases 1 and 2 reach the client callback; it receives both SETUP
    # words in r1/r2, plus actual pointer and phase on the stack.
    assert raw(0x10012fe4,14)==bytes.fromhex('0092019100f5947595e80600a047')
    # New offline reset hook replaces this exact BL, preserving original args
    # and continuation. The subsequent registered reset callback stays stock.
    assert raw(0x100125ae,18)==bytes.fromhex('d5f8b000c3f84421fff7adf96b68002b3ff4')
    # SETUP interrupt prioritization: r1=1; if setup status is nonzero,
    # W1C the old EP0 OUT completion before invoking the setup callback.
    # This does not prove descriptor flushing or deferred callback ordering.
    assert raw(0x10012090,16)==bytes.fromhex('0121c0f84411d0f8ac316bb1c0f8bc11')
    assert raw(0x100120b0,16)==bytes.fromhex('d2f8b000126f9847914bd3f8bc210092')
    assert raw(0x100120da,10)==bytes.fromhex('d2f8b0000221126f9847')
    # Task SETUP processing copies eight setup bytes first, then loads
    # wLength into the IN count; phase-1 callback is after that copy.
    assert raw(0x10012830,30)==bytes.fromhex(
        '0021204604f594720491fff753fbb4f82e312046a4f824310121fff704ff')
    # Both EP0 directions register the same event callback (Thumb pointer).
    assert raw(0x10013032,24)==bytes.fromhex(
        '284621460e4a234600f06ff8284680210b4a234600f069f8')
    assert raw(0x10013070,4)==bytes.fromhex('c5260110')
    # Callback is a single occupied slot, not a FIFO: reject while busy.
    assert raw(0x100126c4,30)==bytes.fromhex(
        '10b5074b1a6842b9064a0124116006481c6071f0cafe204610bd002010bd')
    assert raw(0x100126e4,12)==bytes.fromhex('684b0010584b0010604b0010')
    # Task clears busy only after the selected event has been processed.
    assert raw(0x10012f64,12)==bytes.fromhex('014b00221a604fe4684b0010')
    # Real per-endpoint flush: write selected bit, wait for FLUSH clear,
    # then retry the write if endpoint status is still active. No counter.
    assert raw(0x10011e48,26)==bytes.fromhex(
        '064bc3f8b411054bd3f8b4211142fad1d3f8b8311942f3d17047')
    assert raw(0x10011e64,4)==bytes.fromhex('00600040')
    # Descriptor reuse waits for endpoint inactive before clearing its dTD.
    assert raw(0x10011aa6,20)==bytes.fromhex(
        '224ad2f8b8611e40fad12022284631466ff0cff8')
    # Conditional on intact programmed-count/residual bounds, a single short
    # packet cannot trigger phase 2 for these <=32-byte reader commands.
    for required in (16,24,32):
        programmed=min(required,0x4000)
        assert programmed==required
        token=programmed<<16 | 0x8080
        assert (token>>16)&0x7fff==required
        for residual in range(programmed+1):
            completed=programmed-residual
            assert 0<=completed<=required
            assert (required-completed==0)==(residual==0)
        for received in range(required+1):
            remaining=(required-received)&0xffff
            assert (remaining==0)==(received==required)
        for first in range(required):
            for second in range(required-first+1):
                remaining=(required-first-second)&0xffff
                assert (remaining==0)==(first+second==required)
