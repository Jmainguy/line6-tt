#!/usr/bin/env python3
"""Package the pinned SHARC PBEN query candidate into a complete TMF."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import zlib

from build_phase6_slot_bridge_candidate import STOCK_SHA
from build_sharc_pben_snapshot import build
from l6ia_inventory import Archive, replace_decoded_image, reverse_words
from tmf_inventory import parse_chunks, replace_uncompressed_data


def _unpack_tmf(tmf: bytes) -> bytes:
    chunks = [chunk for chunk in parse_chunks(tmf) if chunk[0] == b"data"]
    if len(chunks) != 1:
        raise ValueError("expected one TMF data chunk")
    _, _, start, size = chunks[0]
    return zlib.decompress(tmf[start : start + size])


def package(stock_tmf: bytes) -> tuple[bytes, bytes, dict]:
    if hashlib.sha256(stock_tmf).hexdigest() != STOCK_SHA:
        raise ValueError("expected pinned stock 2.61 TMF")
    archive_bytes = _unpack_tmf(stock_tmf)
    before = Archive.parse(archive_bytes)
    stock_record = before.images[4]
    stock_image = reverse_words(
        archive_bytes[
            stock_record.payload_offset : stock_record.payload_offset
            + stock_record.payload_length
        ]
    )
    candidate_image, patch_manifest = build(stock_image)
    rebuilt_archive = replace_decoded_image(archive_bytes, 4, candidate_image)
    candidate_tmf = replace_uncompressed_data(stock_tmf, rebuilt_archive)

    recovered = _unpack_tmf(candidate_tmf)
    after = Archive.parse(recovered)
    if len(before.images) != len(after.images):
        raise AssertionError("image count changed")
    for old, new in zip(before.images, after.images, strict=True):
        old_record = archive_bytes[
            old.record_offset : old.payload_offset + old.payload_length]
        new_record = recovered[
            new.record_offset : new.payload_offset + new.payload_length]
        if old.image_id == 4:
            decoded = reverse_words(
                recovered[new.payload_offset : new.payload_offset + new.payload_length]
            )
            if decoded != candidate_image:
                raise AssertionError("candidate image 4 changed in TMF round trip")
        elif old_record != new_record:
            raise AssertionError(f"protected image {old.image_id} record changed")

    manifest = {
        **patch_manifest,
        "format": "amplifi-tt-sharc-pben-query-tmf-v1",
        "stock_tmf_sha256": STOCK_SHA,
        "candidate_tmf_sha256": hashlib.sha256(candidate_tmf).hexdigest(),
        "stock_l6ia_sha256": hashlib.sha256(archive_bytes).hexdigest(),
        "candidate_l6ia_sha256": hashlib.sha256(rebuilt_archive).hexdigest(),
        "image_id": 4,
        "all_other_image_records_identical": True,
        "archive_round_trip_valid": True,
        "installed": False,
        "live_validated": False,
    }
    return candidate_tmf, candidate_image, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_tmf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    tmf, image, manifest = package(args.stock_tmf.read_bytes())
    (args.output / "candidate.tmf").write_bytes(tmf)
    (args.output / "image-04-decoded.bin").write_bytes(image)
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
