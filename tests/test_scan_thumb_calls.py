import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_thumb_calls import bl_target, branch_target, scan


def test_known_forward_backward_and_non_call():
    assert bl_target(0x1000D11E, 0xF7FF, 0xFBB7) == 0x1000C890
    assert bl_target(0x1000C6E4, 0xF074, 0xFAB8) == 0x10080C58
    assert bl_target(0x100127CE, 0xF7FF, 0xBC03) is None  # tail B.W
    assert bl_target(0, 0x2000, 0x2000) is None
    assert branch_target(0x10013204, 0xF7FE, 0xBEA8,
                         include_tail=True) == 0x10011F58
    assert branch_target(0x100127CE, 0xF7FF, 0xBC03,
                         include_tail=True) == 0x10011FD8
    # A conditional B.W has bit 12 clear and a different immediate layout.
    assert branch_target(0, 0xF000, 0x8000, include_tail=True) is None


def test_pinned_usb_calls():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    report = scan(image, {0x10011A74})
    assert report['candidates'] == [dict(address=0x10011F6C, target=0x10011A74),
                                    dict(address=0x10011FEC, target=0x10011A74)]
    assert report['instruction_classification_required']
    with pytest.raises(ValueError):
        scan(b'bad image', {0x10011A74})


def test_expanded_usb_branch_coverage():
    image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
    targets = {0x10011A74, 0x10011F58, 0x10011FD8, 0x100131BC}
    report = scan(image, targets, include_tail=True, include_secondary=True)
    assert [(h['address'], h['target']) for h in report['candidates']] == [
        (0x10011F6C, 0x10011A74), (0x10011FEC, 0x10011A74),
        (0x100127CE, 0x10011FD8), (0x100127E6, 0x10011FD8),
        (0x10012E6A, 0x10011F58), (0x10012F9E, 0x10011F58),
        (0x10013204, 0x10011F58), (0x10013244, 0x100131BC)]
    assert report['scope']['secondary']
    assert report['scope']['unconditional_bw']
    assert not report['scope']['indirect']
