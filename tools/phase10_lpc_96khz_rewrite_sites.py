#!/usr/bin/env python3
"""Pin every currently resolved LPC-side stock-to-96-kHz rewrite site."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

IMAGE_SHA256 = "8fec46953baf78e1e9d451ada9d8fca01d10231134554444d48456d192216d96"
def site(offset: int, expected: str, replacement: str, role: str) -> dict[str, object]:
    return {
        "file_offset": offset,
        "expected_hex": expected,
        "replacement_hex": replacement,
        "role": role,
    }


SITES = [
    site(0x2D84, "3822", "6822", "capture packet high choice 56 -> 104"),
    site(0x2D86, "3022", "6022", "capture packet nominal choice 48 -> 96"),
    site(0x2D8A, "3022", "6022", "capture packet nominal default 48 -> 96"),
    site(0x2D8E, "2822", "5822", "capture packet low choice 40 -> 88"),
    site(0x2ECE, "3836", "6836", "shared four-descriptor buffer stride 56 -> 104"),
    site(0x2EF2, "3822", "6822", "playback endpoint transfer ceiling 56 -> 104"),
    site(0x2F34, "3822", "6822", "capture endpoint transfer ceiling 56 -> 104"),
    site(0x3244, "3023", "6023", "capture producer nominal length 48 -> 96"),
    site(0x33E2, "4bf68032", "47f20077", "construct 0x7700 in saved-unused r7 while preserving r2=1"),
    site(0x33E6, "adf80430", "adf80420", "USB rate minimum high halfword 0 -> 1 from r2"),
    site(0x33EA, "adf80830", "adf80820", "USB rate maximum high halfword 0 -> 1 from r2"),
    site(0x33F6, "adf80220", "adf80270", "USB rate minimum low halfword from r7=0x7700"),
    site(0x33FA, "adf80620", "adf80670", "USB rate maximum low halfword from r7=0x7700"),
    site(0x35B6, "3823", "6823", "constructor maximum length 56 -> 104; following subtract-eight yields 96"),
    site(0x362C, "d80a0020", "80d40020", "capture four-buffer pool 0x20000ad8 -> 0x2000d480"),
    site(0x3630, "580e0020", "80d80020", "playback four-buffer pool 0x20000e58 -> 0x2000d880"),
]


def analyze(image: bytes) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if digest != IMAGE_SHA256:
        raise ValueError("unexpected exact stock LPC image payload")
    for item in SITES:
        offset = int(item["file_offset"])
        expected = bytes.fromhex(str(item["expected_hex"]))
        if image[offset:offset + len(expected)] != expected:
            raise ValueError(f"rewrite site changed at file offset 0x{offset:x}")

    descriptor_window = image[0x33E2:0x3400]
    expected_descriptor = bytes.fromhex(
        "4bf68032adf80430adf80830adf80a30adf80c30adf80220adf80620"
    )
    if descriptor_window[:len(expected_descriptor)] != expected_descriptor:
        raise ValueError("USB rate-range constructor changed")

    return {
        "format": "amplifi-tt-lpc-96khz-rewrite-sites-v1",
        "image_sha256": digest,
        "implementation_rate_hz": 96000,
        "in_place_sites": SITES,
        "unchanged_control_thresholds": [
            {"file_offset": 0x2D42, "value": 83},
            {"file_offset": 0x2D7C, "value": 69},
            {"file_offset": 0x2D80, "value": 97},
        ],
        "rate_descriptor": {
            "file_offset": 0x33E2,
            "stock_low_halfword": "0xbb80",
            "stock_high_halfword": 0,
            "target_low_halfword": "0x7700",
            "target_high_halfword": 1,
            "min_and_max_pairs": 2,
            "single_constant_patch_sufficient": False,
            "same_size_five_instruction_rewrite_resolved": True,
            "register_proof": "r2 remains subtype value 1 until stock MOVW; saved r7 is unused in this branch and can carry low halfword 0x7700",
        },
        "resolved_lpc_geometry_complete": True,
        "resolved_lpc_descriptor_complete": True,
        "coherent_transition_complete": False,
        "remaining_non_lpc_dependencies": [
            "SHARC PCG transition; SPORT/LPC service capacity requires live proof but no additional static format/count edit",
            "CS4272 and CS4392 double-speed mode transition",
            "stock application rate-query result 48000 -> selected mode",
            "atomic sequencing and exact 48000 rollback",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.image.read_bytes()), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
