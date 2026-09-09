#!/usr/bin/env python3
"""Build the resolved, deliberately non-flashable LPC/SHARC 96-kHz payloads."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from analyze_firmware_corpus import SHARC_TAGS, sharc_boot_stream
from phase10_lpc_96khz_rewrite_sites import IMAGE_SHA256 as LPC_SHA, SITES
from sharc_transport_markers import decode_selected, unpack_l48

SHARC_SHA = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
SHARC_WORDS = {
    0x8CF1C: ("0f14c0400008", "0f14c0200004", "PCG CTLA1"),
    0x8CF1E: ("0f1401000100", "0f1401000080", "PCG PW1"),
    0x8CF20: ("0f14c0000200", "0f14c0000100", "PCG CTLA0"),
    0x8F518: ("0f1c0000bb80", "0f1c00017700", "reported rate"),
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def patch_lpc(stock: bytes) -> tuple[bytes, list[dict[str, object]]]:
    if sha(stock) != LPC_SHA:
        raise ValueError("unexpected LPC stock payload")
    output = bytearray(stock)
    edits = []
    for item in SITES:
        offset = int(item["file_offset"])
        old = bytes.fromhex(str(item["expected_hex"]))
        new = bytes.fromhex(str(item["replacement_hex"]))
        if output[offset:offset + len(old)] != old:
            raise ValueError(f"LPC mismatch at 0x{offset:x}")
        output[offset:offset + len(old)] = new
        edits.append({"offset": offset, "length": len(old), "role": item["role"]})
    return bytes(output), edits


def _pack_l48(words: list[int]) -> bytes:
    logical = b"".join(word.to_bytes(6, "little") for word in words)
    if len(words) & 1:
        logical += b"\0" * 6
    return b"".join(logical[i:i + 4][::-1] for i in range(0, len(logical), 4))


def _pm_locations(image: bytes) -> dict[int, tuple[int, int, int]]:
    result = {}
    for stream in sharc_boot_stream(image)["streams"]:
        for block in stream["blocks"]:
            if SHARC_TAGS[block["tag"]][1] != 6:
                continue
            start = block["header_offset"] + 12
            words = unpack_l48(image[start:start + block["stored_payload_bytes"]], block["word_count"])
            for index, word in enumerate(words):
                address = block["target"] + index
                if address in SHARC_WORDS:
                    expected = SHARC_WORDS[address][0]
                    if decode_selected(word, address)["word"] != expected:
                        raise ValueError(f"SHARC mismatch at PM 0x{address:x}")
                    result[address] = (start, block["word_count"], index)
    if set(result) != set(SHARC_WORDS):
        raise ValueError("not all SHARC sites mapped")
    return result


def patch_sharc(stock: bytes) -> tuple[bytes, list[dict[str, object]]]:
    if sha(stock) != SHARC_SHA:
        raise ValueError("unexpected SHARC stock payload")
    output = bytearray(stock)
    edits = []
    locations = _pm_locations(stock)
    by_block: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for address, (start, count, index) in locations.items():
        by_block.setdefault((start, count), []).append((address, index))
    for (start, count), targets in by_block.items():
        stored_length = ((count + 1) & ~1) * 6
        words = unpack_l48(stock[start:start + stored_length], count)
        for address, index in targets:
            old, new, role = SHARC_WORDS[address]
            if words[index] != int(old, 16):
                raise ValueError(f"SHARC logical mismatch at PM 0x{address:x}")
            words[index] = int(new, 16)
            edits.append({"pm_address": address, "logical_index": index, "length": 6, "role": role})
        output[start:start + stored_length] = _pack_l48(words)
    return bytes(output), edits


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("lpc", type=Path)
    parser.add_argument("sharc", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    lpc, lpc_edits = patch_lpc(args.lpc.read_bytes())
    sharc, sharc_edits = patch_sharc(args.sharc.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "image-00-lpc-96khz-NOT-FLASHABLE.bin").write_bytes(lpc)
    (args.output / "image-04-sharc-96khz-NOT-FLASHABLE.bin").write_bytes(sharc)
    report = {
        "format": "amplifi-tt-96khz-dry-run-v1",
        "flashable": False,
        "reason": (
            "stock converters are hard-strapped for single speed; the required "
            "96-kHz board restrap and atomic transition are not implemented"
        ),
        "lpc": {"stock_sha256": LPC_SHA, "candidate_sha256": sha(lpc), "edits": lpc_edits},
        "sharc": {"stock_sha256": SHARC_SHA, "candidate_sha256": sha(sharc), "edits": sharc_edits},
        "rollback": "restore the exact stock payloads named by stock_sha256",
    }
    (args.output / "manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
