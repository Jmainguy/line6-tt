#!/usr/bin/env python3
"""Prove the proposed slot-bridge staging range against acquired card images."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_custom_card_image import decoded_archive
from l6ia_inventory import Archive, reverse_words


ACQUISITIONS = (
    Path("evidence/acquisitions/tt-original-pass1.img"),
    Path("evidence/acquisitions/tt-original-pass2.img"),
)
STOCK_CARD = Path("evidence/derived/card-layout/tt-stock-261-built.img")
STOCK_TMF = Path("/home/jmainguy/Downloads/ToneMatchDesktop_v2_61_00.tmf")
STAGING_START = 0x0A00_0000
STAGING_BYTES = 0x0040_0000
STAGING_END = STAGING_START + STAGING_BYTES
SECTOR_BYTES = 512
LAST_PROVEN_NONZERO_END = 0x09C6_CE93
OUTPUT = Path("evidence/derived/firmware/phase6-slot-bridge-staging-proof.json")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def require_zero_range(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        stream.seek(STAGING_START)
        remaining = STAGING_BYTES
        while remaining:
            block = stream.read(min(1024 * 1024, remaining))
            if not block:
                raise ValueError(f"short staging read from {path}")
            if any(block):
                first = next(i for i, value in enumerate(block) if value)
                raise ValueError(
                    f"nonzero staging byte in {path} at 0x{stream.tell() - len(block) + first:x}"
                )
            digest.update(block)
            remaining -= len(block)
    return digest.hexdigest()


def firmware_constant_occurrences() -> list[dict[str, object]]:
    """Inventory raw boundary byte patterns without treating them as references.

    These values contain several zero bytes and occur frequently in tables and
    encoded payloads.  Raw matches are therefore useful provenance, but they are
    not an executable-reference or ownership test.
    """
    archive_data = decoded_archive(STOCK_TMF.read_bytes())
    archive = Archive.parse(archive_data)
    values = {
        "staging_byte_start": STAGING_START,
        "staging_byte_end": STAGING_END,
        "staging_sector_start": STAGING_START // SECTOR_BYTES,
        "staging_sector_end": STAGING_END // SECTOR_BYTES,
    }
    hits: list[dict[str, object]] = []
    for image in archive.images:
        decoded = reverse_words(
            archive_data[image.payload_offset : image.payload_offset + image.payload_length]
        )
        for name, value in values.items():
            for endian, needle in (
                ("little", struct.pack("<I", value)),
                ("big", struct.pack(">I", value)),
            ):
                offset = decoded.find(needle)
                while offset >= 0:
                    hits.append((image.image_id, name, value, endian))
                    offset = decoded.find(needle, offset + 1)
    counts: dict[tuple[int, str, int, str], int] = {}
    for hit in hits:
        counts[hit] = counts.get(hit, 0) + 1
    return [
        {
            "image_id": image_id,
            "name": name,
            "value": f"0x{value:08x}",
            "endian": endian,
            "count": count,
        }
        for (image_id, name, value, endian), count in sorted(counts.items())
    ]


def build_proof() -> dict[str, object]:
    if STAGING_START % SECTOR_BYTES or STAGING_BYTES % SECTOR_BYTES:
        raise ValueError("staging geometry is not sector aligned")
    if STAGING_START < LAST_PROVEN_NONZERO_END:
        raise ValueError("staging overlaps the final mapped working object")
    paths = (*ACQUISITIONS, STOCK_CARD)
    sizes = {path.stat().st_size for path in paths}
    if len(sizes) != 1 or STAGING_END > next(iter(sizes)):
        raise ValueError("card sizes differ or staging exceeds the card")
    zero_sha = hashlib.sha256(bytes(STAGING_BYTES)).hexdigest()
    cards = []
    for path in paths:
        observed = require_zero_range(path)
        if observed != zero_sha:
            raise AssertionError("zero-range hash mismatch")
        cards.append(
            {
                "path": str(path),
                "card_sha256": sha256_file(path),
                "staging_sha256": observed,
            }
        )
    occurrences = firmware_constant_occurrences()
    proof: dict[str, object] = {
        "format": "line6-tt-slot-bridge-staging-proof-v1",
        "staging_start": f"0x{STAGING_START:08x}",
        "staging_end": f"0x{STAGING_END:08x}",
        "staging_bytes": STAGING_BYTES,
        "staging_first_sector": STAGING_START // SECTOR_BYTES,
        "staging_sector_count": STAGING_BYTES // SECTOR_BYTES,
        "last_proven_nonzero_end": f"0x{LAST_PROVEN_NONZERO_END:08x}",
        "cards": cards,
        "official_firmware_raw_constant_occurrences": occurrences,
        "staging_gate": True,
        "scope": (
            "Direct zero proof on both byte-identical acquisitions and the rebuilt stock card, "
            "and separation from the final mapped working object. Raw constant-pattern "
            "occurrences are inventoried but are not interpreted as executable references."
        ),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(proof, indent=2) + "\n")
    return proof


if __name__ == "__main__":
    try:
        print(json.dumps(build_proof(), indent=2))
    except (OSError, ValueError, AssertionError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
