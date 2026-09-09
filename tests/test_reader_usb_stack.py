"""Pinned allocation/caller frames; not proof of available live stack margin."""
import struct
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_reader_stock_mask import stock_bytes
from scan_thumb_calls import branch_target


def test_usb_stack_allocation_and_forwarding():
    raw=stock_bytes()
    # Registration: r2=stack base, r0=Thumb task entry, r3=0x300 bytes.
    assert raw(0x10013016,14)==bytes.fromhex('134a13484ff440730095f6f782f9')
    assert raw(0x10013064,8)==bytes.fromhex('6c4b001001280110')
    # Allocator saves size r3 in r9, base r2 in r8, and forwards both on
    # stack to task initialization. Size is bytes: fill loop increments 1.
    assert raw(0x1000932c,10)==bytes.fromhex('994685b007460e469046')
    assert raw(0x1000933a,12)==bytes.fromhex('ff2208f8032001334b45f9d1')
    assert raw(0x1000936c,12)==bytes.fromhex('cdf80080cdf80490fff755ff')
    # Task initializer takes base/length from arguments, adds them, stores top.
    assert raw(0x10009224,10)==bytes.fromhex('059d049e044675194560')
    base,size=0x10004b6c,0x300
    assert base+size==0x10004e6c


def test_usb_callback_retained_frames():
    raw=stock_bytes()
    # Nine registers + 28 local bytes = 64-byte task frame.
    assert raw(0x10012800,8)==bytes.fromhex('2de9f04f002387b0')
    # Task calls phase dispatch, checks result, then calls vendor adapter.
    # Prior dispatch returned; do not count its transient frame twice.
    assert branch_target(0x10012eaa,*struct.unpack('<HH',raw(0x10012eaa,4)))==0x10012656
    assert raw(0x10012ec6,8)==bytes.fromhex('0221204698470128')
    # Adapter retains six-register (24-byte) frame across BLX client callback.
    assert raw(0x10012f70,4)==bytes.fromhex('042937b5')
    assert raw(0x10012fe4,14)==bytes.fromhex('0092019100f5947595e80600a047')
    assert raw(0x10012ffe,2)==bytes.fromhex('3ebd')
    # Existing lower stock hook starts after eight registers are pushed (32).
    assert raw(0x1000b8fc,10)==bytes.fromhex('2de9f341684680e80600')
    assert raw(0x1000b912,8)==bytes.fromhex('bdf8064031d1254e')
    caller_frames=9*4+28+6*4+8*4
    assert caller_frames==120
    # Illustrative arithmetic only: no assertion of sufficient margin.
    assert 768-(caller_frames+248)==400


def test_stock_context_frame_and_initial_alignment():
    raw=stock_bytes()
    # Switch saves eight software registers to PSP, not to the handler MSP.
    assert raw(0x10009164,6)==bytes.fromhex('eff308800860')
    assert raw(0x10009178,14)==bytes.fromhex('eff3098121e9f00f016081f30988')
    # Restore MSP, then load task's saved SP; restore eight registers to PSP.
    assert raw(0x1000918a,26)==bytes.fromhex(
        '094a116881f3088801686ff00202b1e8f00f81f30988964662b6')
    assert raw(0x100091a4,2)==bytes.fromhex('7047')
    # Constructor takes top verbatim, reserves 64 bytes, no alignment rounding.
    assert raw(0x100091d0,8)==bytes.fromhex('30b5456845f8203c')
    assert raw(0x1000920a,24)==bytes.fromhex(
        'a5f140044ff0045345f8081c45f80c2c45f8043c046030bd')
    # Important: this stock task top is only four-byte aligned. Future C ABI
    # shim must handle actual entry alignment, not assume it is eight-aligned.
    top=0x10004e6c
    assert top%8==4 and (top-64)%8==4
    software_save=8*4
    architectural_basic_frame=8*4
    optional_alignment_word=4
    allowance=software_save+architectural_basic_frame+optional_alignment_word
    assert allowance==68
    # Conservative subtotal only; nesting on MSP and actual shim remain open.
    assert 768-(120+248+allowance)==332


def test_private_event_reservation_before_stock_frame():
    raw=stock_bytes()
    # Constructor's artificial exception frame: xPSR bit 9 (alignment word)
    # is clear, so exception return doesn't skip an extra word above top.
    assert raw(0x1000920e,4)==bytes.fromhex('4ff00453')
    assert 0x21000000 & (1 << 9)==0
    assert raw(0x10012800,12)==bytes.fromhex('2de9f04f002387b004460593')
    top=0x10004e6c
    reserved_sp=top-16
    event=set(range(reserved_sp,reserved_sp+12))
    saved_lr=set(range(reserved_sp+12,top))
    stock_sp=reserved_sp-64
    stock_frame=set(range(stock_sp,reserved_sp))
    assert reserved_sp==0x10004e5c and stock_sp==0x10004e1c
    assert len(event)==12 and len(saved_lr)==4 and len(stock_frame)==64
    assert not event & saved_lr and not event & stock_frame
    assert not saved_lr & stock_frame
    # Event record meets the adapter's existing range/alignment admission.
    assert reserved_sp%4==0 and 0x10004b6c<=reserved_sp<=0x10004e60
    # The task's original local offsets and four-mod-eight alignment remain
    # unchanged, and offset +14 initialization is below the private record.
    assert stock_sp%8==(top-64)%8==4
    assert set(range(stock_sp+0x14,stock_sp+0x18))<=stock_frame
    # Additional persistent stack cost must be included in future full audit.
    assert 768-(120+16+248+68)==316
