"""Experimental AHB linkage only; does not establish execution permission."""
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from scan_thumb_calls import branch_target


def test_ahb_code_placement():
    builds = []
    for _ in range(2):
        output = subprocess.check_output([
            "bash", str(ROOT / "tools/build_ahb_state_probe.sh"), "--with-ahb-code"
        ], text=True)
        builds.append(Path(output.split("Offline state probe: ")[1].strip()))
    first, second = builds
    names = ("ahb-hook.bin", "ahb-code.bin", "reader-code.bin", "ahb-state.bin",
             "ahb-experimental-code.bin", "id_patch.bin", "reply_patch.bin",
             "fixed_patch.bin", "streamed_patch.bin", "notification_patch.bin",
             "close_patch.bin", "model_patch.bin")
    for name in names:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    near = (first / "ahb-code.bin").read_bytes()
    reader = (first / "reader-code.bin").read_bytes()
    state = (first / "ahb-state.bin").read_bytes()
    ahb = (first / "ahb-experimental-code.bin").read_bytes()
    assert (len(near), len(reader), len(state), len(ahb)) == (2928, 852, 816, 1372)
    assert state == b"TTB3" + bytes(812)
    assert 0x1001731c + len(near) <= 0x10018000
    assert 0x10089930 + len(reader) <= 0x1008a000
    assert 0x200020a4 + len(state) <= 0x200023e0
    assert 0x200023e0 + len(ahb) == 0x2000293c < 0x20004000
    layout = (first / "ahb-layout.txt").read_text()
    assert "There are no relocations" in layout
    assert not subprocess.check_output(["llvm-nm", "--undefined-only",
                                        str(first / "ahb-state.elf")])
    dis = (first / "ahb-disassembly.txt").read_text()
    for address, name in ((0x200023e0, "tt_probe_policy_prepare"),
                          (0x2000253c, "tt_probe_policy_revoke"),
                          (0x2000258c, "tt_probe_policy_submit"),
                          (0x20002750, "tt_wire_status"),
                          (0x200027b4, "tt_wire_prepare"),
                          (0x20002810, "tt_wire_result"),
                          (0x200028b0, "tt_wire_receipt")):
        assert f"{address:08x} <{name}>:" in dis
    # MOVW/MOVT r12 load full odd Thumb address; BX preserves caller LR/SP.
    # These veneers add no stack and do not use a too-short direct AHB BL.
    for address, expected in ((0x10017e78, "42f28d5cc2f2000c6047"),
                              (0x10017e82, "42f23d5cc2f2000c6047")):
        offset = address - 0x1001731c
        assert near[offset:offset+10] == bytes.fromhex(expected)
    for address, target, base, code in (
        (0x10017d96, 0x10017e78, 0x1001731c, near),
        (0x10017dc2, 0x10017e82, 0x1001731c, near),
        (0x10089c4e, 0x10017e82, 0x10089930, reader),
        (0x10089c70, 0x10017e82, 0x10089930, reader),
    ):
        assert branch_target(address, *struct.unpack_from("<HH", code, address-base)) == target
