#!/usr/bin/env python3
"""Fail-closed raw acquisition and comparison for the AMPLIFi TT microSD.

The original card is opened read-only.  This tool never writes to a block
device; its only writable target is a newly created regular image file.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

BLKGETSIZE64 = 0x80081272
CHUNK = 4 * 1024 * 1024


def lsblk() -> dict:
    result = subprocess.run(
        [
            "lsblk",
            "--json",
            "--bytes",
            "--output",
            "NAME,PATH,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,RM,FSTYPE,MOUNTPOINTS,PKNAME",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def flatten(devices: list[dict]) -> list[dict]:
    result: list[dict] = []
    for device in devices:
        result.append(device)
        result.extend(flatten(device.get("children", [])))
    return result


def resolve_source(path: Path, inventory: dict) -> tuple[Path, dict, list[dict]]:
    resolved = path.resolve(strict=True)
    entries = flatten(inventory["blockdevices"])
    matches = [entry for entry in entries if Path(entry["path"]).resolve() == resolved]
    if len(matches) != 1:
        raise RuntimeError(f"source resolves to {len(matches)} lsblk entries, expected one")
    entry = matches[0]
    if entry["type"] != "disk":
        raise RuntimeError("source must be a whole disk, not a partition")
    if not (bool(entry.get("rm")) or entry.get("tran") == "usb"):
        raise RuntimeError("source is neither removable nor USB; refusing possible system disk")
    if entry.get("size", 0) < 1_000_000_000 or entry["size"] > 64_000_000_000:
        raise RuntimeError("source size is outside the expected 1--64 GB card range")
    descendants = [
        candidate
        for candidate in entries
        if candidate.get("pkname") == entry["name"] or candidate is entry
    ]
    mounted = [
        candidate
        for candidate in descendants
        if any(candidate.get("mountpoints") or [])
    ]
    if mounted:
        raise RuntimeError(f"source or child partition is mounted: {mounted}")
    if any("/" in (candidate.get("mountpoints") or []) for candidate in entries if candidate is not entry):
        # This is only a sanity assertion that lsblk did report a root filesystem.
        pass
    else:
        raise RuntimeError("could not identify the host root filesystem; refusing acquisition")
    return resolved, entry, descendants


def device_size(fd: int) -> int:
    return int.from_bytes(fcntl.ioctl(fd, BLKGETSIZE64, b"\0" * 8), "little")


def hash_copy(source: Path, output: Path, expected_size: int) -> dict:
    if output.exists():
        raise RuntimeError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    sha256 = hashlib.sha256()
    blake2b = hashlib.blake2b()
    copied = 0
    source_fd = os.open(source, os.O_RDONLY | os.O_CLOEXEC)
    try:
        actual_size = device_size(source_fd)
        if actual_size != expected_size:
            raise RuntimeError(f"device size changed: lsblk={expected_size}, ioctl={actual_size}")
        output_fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o400)
        try:
            while copied < actual_size:
                data = os.read(source_fd, min(CHUNK, actual_size - copied))
                if not data:
                    raise RuntimeError(f"short source read at byte {copied} of {actual_size}")
                view = memoryview(data)
                while view:
                    written = os.write(output_fd, view)
                    if written <= 0:
                        raise RuntimeError("short image write")
                    view = view[written:]
                sha256.update(data)
                blake2b.update(data)
                copied += len(data)
            os.fsync(output_fd)
        except BaseException:
            os.close(output_fd)
            output.unlink(missing_ok=True)
            raise
        else:
            os.close(output_fd)
    finally:
        os.close(source_fd)
    return {
        "bytes": copied,
        "sha256": sha256.hexdigest(),
        "blake2b": blake2b.hexdigest(),
    }


def hash_file(path: Path) -> dict:
    if not stat.S_ISREG(path.stat().st_mode):
        raise RuntimeError(f"not a regular file: {path}")
    sha256 = hashlib.sha256()
    blake2b = hashlib.blake2b()
    size = 0
    with path.open("rb") as handle:
        while data := handle.read(CHUNK):
            sha256.update(data)
            blake2b.update(data)
            size += len(data)
    return {"bytes": size, "sha256": sha256.hexdigest(), "blake2b": blake2b.hexdigest()}


def verify(first: Path, second: Path) -> dict:
    first_hash = hash_file(first)
    second_hash = hash_file(second)
    if first_hash != second_hash:
        raise RuntimeError(f"acquisitions differ: first={first_hash}, second={second_hash}")
    with first.open("rb") as left, second.open("rb") as right:
        offset = 0
        while True:
            a = left.read(CHUNK)
            b = right.read(CHUNK)
            if a != b:
                raise RuntimeError(f"byte comparison failed near offset {offset}")
            if not a:
                break
            offset += len(a)
    return first_hash


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory", help="print authoritative lsblk JSON")
    acquire = commands.add_parser("acquire", help="copy one whole removable disk read-only")
    acquire.add_argument("source", type=Path)
    acquire.add_argument("output", type=Path)
    acquire.add_argument("--confirm-device", required=True, help="must equal resolved /dev path")
    compare = commands.add_parser("verify", help="hash and byte-compare two raw acquisitions")
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)
    args = parser.parse_args()

    if args.command == "inventory":
        print(json.dumps(lsblk(), indent=2, sort_keys=True))
    elif args.command == "acquire":
        inventory = lsblk()
        source, entry, _ = resolve_source(args.source, inventory)
        if args.confirm_device != str(source):
            raise RuntimeError(
                f"--confirm-device must exactly equal resolved source {source}, got {args.confirm_device}"
            )
        result = hash_copy(source, args.output, int(entry["size"]))
        print(json.dumps({"source": str(source), "identity": entry, **result}, indent=2))
    else:
        print(json.dumps(verify(args.first, args.second), indent=2))


if __name__ == "__main__":
    main()
