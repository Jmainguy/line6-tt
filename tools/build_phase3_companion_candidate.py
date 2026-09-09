#!/usr/bin/env python3
"""Build the same-size Phase-3 monitor across MainCode and both companions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import subprocess

from amplifi_firmware import refresh_checksums, validate_image
from build_phase2_candidate import changed_runs, unpack_tmf
from l6ia_inventory import Archive, replace_decoded_image, reverse_words
from tmf_inventory import replace_uncompressed_data


STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
OUTPUT = Path("evidence/derived/firmware/phase3/companion-candidate")
HOOK_OFFSET = 0x60 + (0x10002A7C - 0x10000000)
COMPANION_OFFSET = 0x60 + (0x1008F59C - 0x10080000)
EXPECTED_HOOK = bytes.fromhex("012e10d1")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decoded_image(archive_data: bytes, image_id: int) -> bytes:
    image = Archive.parse(archive_data).images[image_id]
    return reverse_words(
        archive_data[image.payload_offset : image.payload_offset + image.payload_length]
    )


def main() -> int:
    repo = Path(__file__).resolve().parent.parent
    subprocess.run([str(repo / "tools/build_phase3_companion_monitor.sh")], check=True)
    build = repo / "evidence/derived/firmware/phase3/companion-build"
    hook = (build / "hook.bin").read_bytes()
    payload = (build / "payload.bin").read_bytes()
    if len(hook) != 4:
        raise ValueError("hook is not exactly four bytes")

    stock_tmf = STOCK_TMF.read_bytes()
    stock_archive = unpack_tmf(stock_tmf)
    original_archive = Archive.parse(stock_archive)
    candidate_archive = stock_archive
    ledgers = []
    desired_hashes = {}
    for image_id in (0, 2, 3):
        stock = decoded_image(stock_archive, image_id)
        candidate = bytearray(stock)
        if image_id == 0:
            if stock[HOOK_OFFSET : HOOK_OFFSET + 4] != EXPECTED_HOOK:
                raise ValueError("image-0 stock hook mismatch")
            candidate[HOOK_OFFSET : HOOK_OFFSET + 4] = hook
        else:
            end = COMPANION_OFFSET + len(payload)
            if end > len(stock) or any(stock[COMPANION_OFFSET:end]):
                raise ValueError(f"image {image_id} companion host is not zero-filled")
            candidate[COMPANION_OFFSET:end] = payload
        candidate = bytearray(refresh_checksums(bytes(candidate)))
        validate_image(bytes(candidate))
        if len(candidate) != len(stock):
            raise AssertionError("same-size candidate changed an image length")
        candidate_archive = replace_decoded_image(candidate_archive, image_id, bytes(candidate))
        desired_hashes[str(image_id)] = sha256(candidate)
        ledgers.append({
            "image_id": image_id,
            "size": len(candidate),
            "stock_sha256": sha256(stock),
            "candidate_sha256": sha256(candidate),
            "changed_runs": changed_runs(stock, bytes(candidate)),
        })

    candidate_tmf = replace_uncompressed_data(stock_tmf, candidate_archive)
    rebuilt_archive = unpack_tmf(candidate_tmf)
    rebuilt = Archive.parse(rebuilt_archive)
    if [image.payload_length for image in rebuilt.images] != [
        image.payload_length for image in original_archive.images
    ]:
        raise AssertionError("L6IA image lengths changed")
    unchanged = []
    for image_id in (1, 4, 5, 6, 7, 8, 9):
        before = decoded_image(stock_archive, image_id)
        after = decoded_image(rebuilt_archive, image_id)
        if before != after:
            raise AssertionError(f"protected image {image_id} changed")
        unchanged.append(image_id)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    artifact = OUTPUT / "ToneMatchDesktop_v2_61_00_phase3-companion-monitor.tmf"
    artifact.write_bytes(candidate_tmf)
    manifest = {
        "format": "line6-tt-phase3-companion-monitor",
        "stock_tmf_sha256": sha256(stock_tmf),
        "candidate_tmf_sha256": sha256(candidate_tmf),
        "candidate_tmf_bytes": len(candidate_tmf),
        "all_image_lengths_equal_stock": True,
        "patched_images": [0, 2, 3],
        "protected_images_exact": unchanged,
        "hook_runtime": "0x10002a7c..0x10002a7f",
        "companion_runtime": f"0x1008f59c..0x{0x1008f59c + len(payload):08x}",
        "common_zero_tail_end": "0x1009217c",
        "payload_bytes": len(payload),
        "remaining_common_zero_tail": 0x1009217C - 0x1008F59C - len(payload),
        "desired_image_sha256": desired_hashes,
        "image_ledgers": ledgers,
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
