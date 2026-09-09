"""Pinned stock mask ABI plus conditional nesting model, not live IRQ proof."""
import hashlib
from pathlib import Path
import struct
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA
from scan_thumb_calls import branch_target


def stock_bytes():
    data=(ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    assert hashlib.sha256(data).hexdigest()==STOCK_SHA
    elements=parse_primary_elements(data)
    def raw(address,length):
        e=next(e for e in elements if e.destination<=address and address+length<=e.runtime_end)
        offset=e.file_offset_for_runtime(address)
        return data[offset:offset+length]
    return raw


def test_stock_mask_abi_and_queue_saved_token():
    raw=stock_bytes()
    # MRS PRIMASK; CPSID; AND bit0; XOR 1; BX LR. No stack or calls.
    assert raw(0x1001640e,16)==bytes.fromhex('eff3108072b600f0010080f001007047')
    # CBZ token -> BX LR; otherwise CPSIE then return. No unconditional enable.
    assert raw(0x1001641e,6)==bytes.fromhex('00b162b67047')
    # Queue wrapper preserves its enter token in callee-saved r5, restores it
    # to r0 after nested signal, then invokes the matching exit thunk.
    assert raw(0x10084530,6)==bytes.fromhex('3368054643b9')
    assert raw(0x10084548,6)==bytes.fromhex('2846fff7aaff')
    # Signal preserves its own token in r6 and returns that value on both
    # found-task and no-task paths, not a zero/one value inferred by caller.
    assert raw(0x100165d2,6)==bytes.fromhex('fff71cff0646')
    assert raw(0x100165ec,12)==bytes.fromhex('304643f002032361fff713ff')
    assert raw(0x10016616,10)==bytes.fromhex('304688bf2b60fff7fffe')
    for address,target in ((0x1008449e,0x1001640e),(0x100844a2,0x1001641e),
                           (0x1008446e,0x100165ce)):
        assert branch_target(address,*struct.unpack('<HH',raw(address,4)),include_tail=True)==target


@pytest.mark.parametrize('entry_mask',[0,1])
@pytest.mark.parametrize('depth',range(1,9))
def test_conditional_nested_stock_mask_model(entry_mask,depth):
    # Interpret the pinned primitive's bit operations, with privileged MRS/
    # CPSID/CPSIE and no asynchronous mask writer as explicit prerequisites.
    mask=entry_mask
    outer_saved=mask
    mask=1
    saved=[]
    for _ in range(depth):
        token=(mask&1)^1
        mask=1
        saved.append(token)
    assert saved==[0]*depth
    for token in reversed(saved):
        if token:
            mask=0
        assert mask==1
    mask=outer_saved
    assert mask==entry_mask


def test_stock_unmasked_entry_restores_enabled():
    token=(0&1)^1
    mask=1
    assert token==1
    if token:
        mask=0
    assert mask==0
