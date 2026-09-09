#!/usr/bin/env python3
"""Build the offline Phase-2 monitor-host proof and a complete byte ledger.

The result reserves request 0x69 but intentionally implements no monitor
commands.  It must not be installed; it exists to prove placement, branching,
container integrity, and exact rollback bytes before Phase 3.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

from amplifi_firmware import refresh_checksums, validate_image
from l6ia_inventory import Archive, replace_decoded_image_resized, reverse_words
from tmf_inventory import parse_chunks, replace_uncompressed_data


PRIMARY_BASE = 0x10000000
SECONDARY_BASE = 0x14010000
PRIMARY_FILE_OFFSET = 0x60
HOOK_ADDRESS = 0x10002A7C
VENEER_ADDRESS = 0x10000250
PAYLOAD_ADDRESS = 0x1402D004
MAINCODE_BANK_END = 0x14030000
EXPECTED_HOOK = bytes.fromhex("012e10d1")
EXPECTED_VENEER = bytes(8)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unpack_tmf(tmf: bytes) -> bytes:
    for tag, _, start, size in parse_chunks(tmf):
        if tag == b"data":
            return zlib.decompress(tmf[start : start + size])
    raise ValueError("TMF has no data chunk")


def decoded_offset(address: int, primary_end: int) -> int:
    if PRIMARY_BASE <= address < PRIMARY_BASE + primary_end - PRIMARY_FILE_OFFSET:
        return PRIMARY_FILE_OFFSET + address - PRIMARY_BASE
    if address >= SECONDARY_BASE:
        return primary_end + address - SECONDARY_BASE
    raise ValueError(f"address 0x{address:08x} is outside mapped image")


def changed_runs(before: bytes, after: bytes) -> list[dict[str, object]]:
    runs: list[dict[str, object]] = []
    limit = max(len(before), len(after))
    start: int | None = None
    for offset in range(limit):
        different = (before[offset] if offset < len(before) else None) != (
            after[offset] if offset < len(after) else None
        )
        if different and start is None:
            start = offset
        if start is not None and (not different or offset == limit - 1):
            end = offset if not different else offset + 1
            runs.append(
                {
                    "decoded_offset": start,
                    "length": end - start,
                    "original_hex": before[start:end].hex(),
                    "patched_hex": after[start:end].hex(),
                }
            )
            start = None
    return runs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stock-tmf",
        type=Path,
        default=Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("evidence/derived/firmware/phase2/candidate"),
    )
    parser.add_argument("--build-script", default="tools/build_phase2_monitor_host.sh")
    parser.add_argument(
        "--build-dir", default="evidence/derived/firmware/phase2/monitor-host-build"
    )
    parser.add_argument(
        "--artifact-name", default="ToneMatchDesktop_v2_61_00_phase2-host-proof.tmf"
    )
    parser.add_argument("--warning", default="OFFLINE HOST PROOF ONLY; DO NOT INSTALL")
    args = parser.parse_args()

    repo = Path(__file__).resolve().parent.parent
    subprocess.run([str(repo / args.build_script)], check=True)
    build = repo / args.build_dir
    hook = (build / "hook.bin").read_bytes()
    veneer = (build / "veneer.bin").read_bytes()
    payload = (build / "payload.bin").read_bytes()
    if len(hook) != 4 or len(veneer) != 8:
        raise ValueError("hook or veneer has an unexpected size")
    if PAYLOAD_ADDRESS + len(payload) > MAINCODE_BANK_END:
        raise ValueError("payload exceeds the bounded MainCode bank")

    stock_tmf = args.stock_tmf.read_bytes()
    stock_archive = unpack_tmf(stock_tmf)
    archive = Archive.parse(stock_archive)
    image = archive.images[0]
    wire = stock_archive[image.payload_offset : image.payload_offset + image.payload_length]
    stock = reverse_words(wire)
    validate_image(stock)
    primary_end = struct.unpack_from("<I", stock, 4)[0]
    hook_offset = decoded_offset(HOOK_ADDRESS, primary_end)
    veneer_offset = decoded_offset(VENEER_ADDRESS, primary_end)
    payload_offset = decoded_offset(PAYLOAD_ADDRESS, primary_end)
    if stock[hook_offset : hook_offset + 4] != EXPECTED_HOOK:
        raise ValueError("stock hook bytes do not match audited request dispatcher")
    if stock[veneer_offset : veneer_offset + 8] != EXPECTED_VENEER:
        raise ValueError("stock veneer cave is not the audited zero padding")
    if payload_offset != len(stock):
        raise ValueError("payload address is not the exact end of the stock secondary image")

    candidate = bytearray(stock)
    candidate[hook_offset : hook_offset + 4] = hook
    candidate[veneer_offset : veneer_offset + 8] = veneer
    candidate.extend(payload)
    struct.pack_into("<I", candidate, 0x28, len(candidate) - primary_end)
    candidate = bytearray(refresh_checksums(bytes(candidate)))
    validate_image(bytes(candidate))

    candidate_archive = replace_decoded_image_resized(stock_archive, 0, bytes(candidate))
    candidate_tmf = replace_uncompressed_data(stock_tmf, candidate_archive)
    rebuilt_archive = unpack_tmf(candidate_tmf)
    reparsed = Archive.parse(rebuilt_archive)
    if reparsed.images[0].payload_length != len(candidate):
        raise AssertionError("rebuilt archive did not retain candidate length")
    preserved_images: list[dict[str, object]] = []
    for old, new in zip(archive.images[1:], reparsed.images[1:], strict=True):
        old_decoded = reverse_words(
            stock_archive[old.payload_offset : old.payload_offset + old.payload_length]
        )
        new_decoded = reverse_words(
            rebuilt_archive[new.payload_offset : new.payload_offset + new.payload_length]
        )
        if old_decoded != new_decoded:
            raise AssertionError(f"image {old.image_id} changed while rebuilding image 0")
        preserved_images.append(
            {
                "image_id": old.image_id,
                "size": len(old_decoded),
                "decoded_sha256": sha256(old_decoded),
            }
        )

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    (output / "image-00-stock-decoded.bin").write_bytes(stock)
    (output / "image-00-phase2-decoded.bin").write_bytes(candidate)
    (output / args.artifact_name).write_bytes(candidate_tmf)
    ledger = {
        "warning": args.warning,
        "stock_tmf": str(args.stock_tmf),
        "stock_tmf_sha256": sha256(stock_tmf),
        "candidate_tmf_sha256": sha256(candidate_tmf),
        "stock_image0_size": len(stock),
        "candidate_image0_size": len(candidate),
        "stock_image0_sha256": sha256(stock),
        "candidate_image0_sha256": sha256(candidate),
        "primary_end": primary_end,
        "secondary_length": len(candidate) - primary_end,
        "placements": [
            {"purpose": "dispatcher branch", "address": HOOK_ADDRESS, "size": len(hook)},
            {"purpose": "absolute veneer", "address": VENEER_ADDRESS, "size": len(veneer)},
            {"purpose": "request wrapper", "address": PAYLOAD_ADDRESS, "size": len(payload)},
        ],
        "maincode_append_limit": MAINCODE_BANK_END,
        "remaining_append_bytes": MAINCODE_BANK_END - PAYLOAD_ADDRESS - len(payload),
        "unchanged_images": preserved_images,
        "decoded_changed_runs": changed_runs(stock, bytes(candidate)),
        "rollback": "Restore every original_hex run, truncate image 0 to stock_image0_size, and rebuild all integrity layers.",
    }
    (output / "changed-byte-ledger.json").write_text(json.dumps(ledger, indent=2) + "\n")
    print(json.dumps(ledger, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
