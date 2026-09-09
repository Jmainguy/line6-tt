"""Offline ARM size/ABI evidence, not installed placement or execution proof."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reader_wire_arm_cost(tmp_path):
    sections = []
    expected = {"tt_wire_status": 28, "tt_wire_prepare": 16,
                "tt_wire_result": 40, "tt_wire_receipt": 40}
    for attempt in range(2):
        directory = tmp_path / str(attempt)
        directory.mkdir()
        obj = directory / "wire.o"
        subprocess.run([
            "clang", "--target=armv7m-none-eabi", "-mcpu=cortex-m3", "-mthumb",
            "-Oz", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
            "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-fstack-usage",
            "-I", str(ROOT / "firmware"), "-c",
            str(ROOT / "tests/reader_wire_arm_probe.c"), "-o", str(obj),
        ], check=True)
        code = directory / "code.bin"
        subprocess.run(["llvm-objcopy", "--dump-section", f".text={code}",
                        str(obj)], check=True)
        sections.append(code.read_bytes())
        assert not subprocess.check_output(["llvm-nm", "--undefined-only", str(obj)])
        frames = {}
        for line in obj.with_suffix(".su").read_text().splitlines():
            location, size, kind = line.split("\t")
            assert kind == "static"
            frames[location.rsplit(":", 1)[1]] = int(size)
        assert frames == expected
    assert sections[0] == sections[1]
    assert len(sections[0]) == 492
