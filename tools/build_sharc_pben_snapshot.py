#!/usr/bin/env python3
"""Build the same-size, read-only SHARC PBEN system-query candidate.

Stock operation 0x20 selectors 4..11 all target the common error path.  This
candidate assigns selectors 4..7 to one compact handler.  The stock dispatcher
leaves selector-1 in M4, so the handler maps 3..6 to IOP addresses
0x2478..0x247b, reads exactly one PBEN register, and rejoins the stock scalar
reply path.  Selector 12 is explicitly moved to the common error target because
its original handler bytes provide the bounded patch host.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from analyze_firmware_corpus import sharc_boot_stream
from sharc_transport_markers import IMAGE_SHA256, decode_selected, unpack_l48


HANDLER = 0x8F51C
COMMON_REPLY = 0x8F512
QUERY_TABLE = 0xB7337
PBEN_FIRST = 0x2478
PBEN_LAST = 0x247B


def pack_l48(words: list[int]) -> bytes:
    """Inverse of the pinned CCES paired-L48 loader packing."""
    if any(word < 0 or word >= 1 << 48 for word in words):
        raise ValueError("L48 word outside 48 bits")
    padded = words + ([0] if len(words) & 1 else [])
    logical = b"".join(word.to_bytes(6, "little") for word in padded)
    return b"".join(logical[index : index + 4][::-1]
                    for index in range(0, len(logical), 4))


def encode_register_transfer(source: int, destination: int) -> int:
    """Encode unconditional Type5a UREG-to-UREG transfer with no compute."""
    if not (0 <= source < 128 and 0 <= destination < 128):
        raise ValueError("UREG code outside seven bits")
    return (0x703E00000000
            | ((source >> 2) & 0x1F) << 38
            | (source & 0x3) << 31
            | destination << 23)


def encode_index_modify(index: int, immediate: int) -> int:
    """Encode unconditional Type19a MODIFY(Ix, immediate) -> Ix."""
    if not (0 <= index < 8 and 0 <= immediate <= 0xFFFFFFFF):
        raise ValueError("unsupported index or immediate")
    return 0x160000000000 | index << 32 | immediate


def encode_type15_read(index: int, ureg: int, modifier: int = 0) -> int:
    """Encode a non-updating DM Type15a read."""
    if not (0 <= index < 8 and 0 <= ureg < 128 and 0 <= modifier <= 0xFFFFFFFF):
        raise ValueError("unsupported Type15a field")
    return 0xA00000000000 | index << 41 | ureg << 32 | modifier


def encode_relative_jump(address: int, target: int, delayed: bool = False) -> int:
    displacement = target - address
    if not (-(1 << 23) <= displacement < (1 << 23)):
        raise ValueError("relative jump outside 24-bit displacement")
    return (0x070000000000 | 0x003E00000000
            | (1 << 26 if delayed else 0)
            | (displacement & 0xFFFFFF))


def _find_block(layout: dict, name: str, address: int) -> dict:
    hits = []
    for stream in layout["streams"]:
        for block in stream["blocks"]:
            if block["name"] == name and block["target"] <= address < (
                    block["target"] + block["word_count"]):
                hits.append(block)
    if len(hits) != 1:
        raise ValueError(f"expected one {name} block for {address:#x}")
    return hits[0]


def _handler_words() -> list[int]:
    # M4 contains selector-1.  Selectors 4..7 therefore produce 3..6;
    # adding 0x2475 maps them exactly to PBEN0..3.
    return [
        encode_register_transfer(36, 20),       # I4 = M4
        encode_index_modify(4, 0x2475),         # I4 = I4 + 0x2475
        encode_type15_read(4, 28),              # I12 = DM(I4, 0)
        encode_relative_jump(HANDLER + 3, COMMON_REPLY, delayed=True),
        0xAD1CFFFFFF74,                          # DM(I6,-140) = I12
        0x727F01000000,                          # R2 = M6
    ]


def build(stock: bytes) -> tuple[bytes, dict]:
    if hashlib.sha256(stock).hexdigest() != IMAGE_SHA256:
        raise ValueError("expected pinned stock SHARC image 4")
    result = bytearray(stock)
    layout = sharc_boot_stream(stock)

    pm_block = _find_block(layout, "INIT_L48", HANDLER)
    pm_start = pm_block["header_offset"] + 12
    pm_stored = pm_block["stored_payload_bytes"]
    pm_words = unpack_l48(stock[pm_start : pm_start + pm_stored],
                          pm_block["word_count"])
    handler_words = _handler_words()
    pm_index = HANDLER - pm_block["target"]
    original_handler = pm_words[pm_index : pm_index + len(handler_words)]
    expected_original = [
        0x1002000B7F2A, 0xAD02FFFFFF74, 0x0F04000B7F2A,
        0x18040008DE67, 0x5FFE81000000, 0x5FFEB1800000,
    ]
    if original_handler != expected_original:
        raise ValueError("stock query-12 handler host changed")
    pm_words[pm_index : pm_index + len(handler_words)] = handler_words
    packed_pm = pack_l48(pm_words)
    if len(packed_pm) != pm_stored:
        raise ValueError("patched PM block changed size")
    result[pm_start : pm_start + pm_stored] = packed_pm

    dm_block = _find_block(layout, "INIT_L32", QUERY_TABLE)
    dm_start = dm_block["header_offset"] + 12
    dm_size = dm_block["payload_bytes"]
    dm_words = list(struct.unpack(f">{dm_block['word_count']}I",
                                  stock[dm_start : dm_start + dm_size]))
    table_index = QUERY_TABLE - dm_block["target"]
    stock_table = dm_words[table_index : table_index + 12]
    expected_table = [
        0x8F510, 0x8F513, 0x8F518,
        0x8F512, 0x8F512, 0x8F512, 0x8F512,
        0x8F512, 0x8F512, 0x8F512, 0x8F512,
        0x8F51C,
    ]
    if stock_table != expected_table:
        raise ValueError("stock operation-0x20 query table changed")
    candidate_table = stock_table.copy()
    candidate_table[3:7] = [HANDLER] * 4
    candidate_table[11] = COMMON_REPLY
    dm_words[table_index : table_index + 12] = candidate_table
    packed_dm = struct.pack(f">{len(dm_words)}I", *dm_words)
    result[dm_start : dm_start + dm_size] = packed_dm

    changed = [index for index, (before, after) in enumerate(zip(stock, result))
               if before != after]
    candidate = bytes(result)
    manifest = {
        "format": "amplifi-tt-sharc-pben-query-v1",
        "stock_sha256": IMAGE_SHA256,
        "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
        "same_size": len(candidate) == len(stock),
        "image_bytes": len(candidate),
        "changed_byte_count": len(changed),
        "changed_byte_offsets": changed,
        "operation": 0x20,
        "selectors": {
            str(selector): {
                "handler": HANDLER,
                "register": PBEN_FIRST + selector - 4,
                "register_name": f"SRU_PBEN{selector - 4}",
                "access": "one direct 32-bit read",
            }
            for selector in range(4, 8)
        },
        "selector_12_target": COMMON_REPLY,
        "handler_address": HANDLER,
        "handler_words": [f"{word:012x}" for word in handler_words],
        "handler_decoded": [decode_selected(word, HANDLER + index)
                            for index, word in enumerate(handler_words)],
        "query_table_before": stock_table,
        "query_table_after": candidate_table,
        "safety": [
            "same-size image-4 payload",
            "selectors 4..7 perform one fixed PBEN read and rejoin the stock scalar reply",
            "no IOP/control-register write is introduced; the only write in the stub is the stock scalar-reply stack store",
            "selector 12 is moved to the pre-existing common error/reply path",
            "all other operation and query dispatch entries are byte-identical",
        ],
    }
    return candidate, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    candidate, manifest = build(args.stock.read_bytes())
    args.output.write_bytes(candidate)
    if args.manifest:
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    else:
        print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
