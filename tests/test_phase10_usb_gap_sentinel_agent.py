import hashlib
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]


def build(path: pathlib.Path) -> bytes:
    subprocess.run(
        ["sh", str(ROOT / "tools/build_phase10_usb_gap_sentinel_agent.sh"), str(path)],
        check=True,
    )
    return (path / "sentinel.bin").read_bytes()


def test_sentinel_is_deterministic_and_bounded(tmp_path):
    one = build(tmp_path / "one")
    two = build(tmp_path / "two")
    assert one == two
    assert len(one) <= 0x1C00
    assert one[:4] == b"AGT1"
    assert hashlib.sha256(one).hexdigest() == hashlib.sha256(two).hexdigest()


def test_fixed_96khz_pools_and_fail_closed_report_are_compiled(tmp_path):
    build_dir = tmp_path / "build"
    build(build_dir)
    text = (build_dir / "disassembly.txt").read_text()
    source = (ROOT / "firmware/phase10-usb-gap-sentinel-agent.c").read_text()
    assert "POOL_BYTES=416" in source
    assert "0x2000d480u" in source and "0x2000d880u" in source
    assert "capture_restore|playback_restore" in source
    assert "UGP1" not in source  # emitted bytewise, avoiding an endian-dependent literal
    assert "dsb" in text
