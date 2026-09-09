#!/usr/bin/env python3
"""Build a deterministic MainCode candidate with bounded agent-command OUT."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from amplifi_firmware import refresh_checksums
from amplifi_loader_elements import parse_primary_elements
from package_ahb_bridge_probe import package_archive, NEAR
from probe_ahb_element_extension import extend_for_offline_test

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence/acquisitions/u6-20260831/installed-ahb-word-image-00.bin"
STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compile_once(path: Path):
    path.mkdir(parents=True)
    common = [
        "--target=armv7m-none-eabi", "-mcpu=cortex-m3", "-mthumb", "-Oz", "-flto",
        "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-fno-unwind-tables",
        "-fno-asynchronous-unwind-tables",
    ]
    subprocess.run([
        "clang", "--target=armv7m-none-eabi", "-mcpu=cortex-m3", "-mthumb", "-c",
        str(ROOT / "firmware/phase6-agent-loader-host.S"), "-o", str(path / "host.o"),
    ], check=True)
    sources = [
        ("phase6-agent-loader.c", "loader.o", ["-DTT_AGENT_COMMAND_OUT_V2"]),
        ("phase6-slot-bridge.c", "bridge.o", ["-DPHASE6_UPDATE_ONLY"]),
        ("tt-crc32.c", "crc.o", []),
    ]
    for source, output, defines in sources:
        subprocess.run([
            "clang", *common, *defines, "-c", str(ROOT / "firmware" / source),
            "-o", str(path / output),
        ], check=True)
    elf = path / "candidate.elf"
    subprocess.run([
        "ld.lld", "-T", str(ROOT / "firmware/phase6-agent-loader-host.ld"),
        str(path / "host.o"), str(path / "loader.o"), str(path / "bridge.o"),
        str(path / "crc.o"), "-o", str(elf),
    ], check=True)
    outputs = []
    for section, name in [
        (".hook", "hook.bin"), (".payload", "payload.bin"), (".ahb_state", "state.bin")
    ]:
        subprocess.run([
            "llvm-objcopy", "--dump-section", f"{section}={path / name}", str(elf)
        ], check=True)
        outputs.append((path / name).read_bytes())
    with (path / "disassembly.txt").open("wb") as output:
        subprocess.run(["llvm-objdump", "-d", str(elf)], stdout=output, check=True)
    with (path / "layout.txt").open("wb") as output:
        subprocess.run(["llvm-readelf", "-S", "-s", "-r", str(elf)], stdout=output, check=True)
    return tuple(outputs)


def package(base: bytes, hook: bytes, code: bytes, state: bytes) -> bytes:
    original = parse_primary_elements(base)
    first = original[0]
    tail = state + bytes((-(1 + len(state))) % 4)
    image = bytearray(extend_for_offline_test(base, tail))
    elements = parse_primary_elements(image)
    hook_offset = first.file_offset_for_runtime(0x1000B97C)
    image[hook_offset:hook_offset + 4] = hook
    code_offset = first.file_offset_for_runtime(NEAR)
    image[code_offset:first.data_end] = code + bytes(first.runtime_end - NEAR - len(code))
    result = refresh_checksums(bytes(image))
    assert elements[:2] == original[:2]
    assert result[first.data_offset:code_offset] == base[first.data_offset:code_offset]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    base = BASE.read_bytes()
    stock = STOCK_TMF.read_bytes()
    builds = [compile_once(args.output / f"build{number}") for number in (1, 2)]
    if builds[0] != builds[1]:
        raise ValueError("independent builds differ")
    hook, code, state = builds[0]
    image = package(base, hook, code, state)
    tmf = package_archive(stock, image)
    (args.output / "image-00-decoded.bin").write_bytes(image)
    (args.output / "candidate.tmf").write_bytes(tmf)
    (args.output / "rollback-image-00.bin").write_bytes(base)
    manifest = {
        "format": "line6-tt-agent-loader-v2",
        "base_sha256": sha(base),
        "image_sha256": sha(image),
        "tmf_sha256": sha(tmf),
        "hook_bytes": len(hook),
        "permanent_code_bytes": len(code),
        "state_bytes": len(state),
        "near_headroom": 0x10018000 - NEAR - len(code),
        "agent_window_start": "0x20002400",
        "agent_window_end": "0x20004000",
        "loader_features": {"command_out": True, "max_payload": 64},
        "independent_builds_equal": True,
        "update_bridge_retained": True,
        "installed": False,
        "live_validated": False,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
