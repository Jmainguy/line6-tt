#!/usr/bin/env python3
"""Extract the initialized SHARC event table and fixed callback records.

This is deliberately a structural analyzer. It proves initialized PM/DM
contents and direct instruction relationships, but does not assign application
semantics to event numbers or callback arguments.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from analyze_firmware_corpus import sharc_boot_stream
from sharc_transport_markers import IMAGE_SHA256, decode_selected, unpack_l48

EVENT_RECORD_INITIALIZER = 0x8C261
EVENT_RECORD_INITIALIZER_SPAN = (0x8C261, 0x8C26B)
DISPATCH_TABLE = (0xB34D8, 0xB34E4)
ADJACENT_FUNCTION_WORDS = (0xB34D4, 0xB34E9)
SOURCE_PATH = (0xB34EA, 0xB3518)
EVENT_KIND_TABLE = (0xB34E4, 0xB34E9)
EVENT_HANDLER = 0x8D8A5
OBJECT_CONSTRUCTION_SPAN = (0x8DAE3, 0x8DAE9)


def initialized_maps(data: bytes) -> tuple[dict[int, int], dict[int, int]]:
    """Return initialized program (48-bit) and data (32-bit) words."""
    if hashlib.sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError("image 4 SHA-256 mismatch")
    pm: dict[int, int] = {}
    dm: dict[int, int] = {}
    for stream in sharc_boot_stream(data)["streams"]:
        for block in stream["blocks"]:
            offset = block["header_offset"] + 12
            if block["tag"] == 5:
                words = unpack_l48(
                    data[offset : offset + block["stored_payload_bytes"]],
                    block["word_count"],
                )
                target = block["target"]
                pm.update((target + index, word) for index, word in enumerate(words))
            elif block["tag"] == 4:
                body = data[offset : offset + block["payload_bytes"]]
                target = block["target"]
                dm.update(
                    (target + index, int.from_bytes(body[index * 4 : index * 4 + 4], "big"))
                    for index in range(block["word_count"])
                )
    return pm, dm


def instruction_window(pm: dict[int, int], first: int, end: int) -> list[dict]:
    return [decode_selected(pm[address], address) for address in range(first, end)]


def direct_references(pm: dict[int, int], first: int, end: int) -> list[dict]:
    references = []
    for address, word in sorted(pm.items()):
        decoded = decode_selected(word, address)
        for field in ("target", "immediate", "direct_address"):
            value = decoded.get(field)
            if value is not None and first <= value < end:
                references.append({"field": field, "instruction": decoded})
    return references


def register_source(pm: dict[int, int], call: int, code: int) -> dict:
    """Find the closest straight-line assignment in the eight prior words."""
    for address in range(call - 1, call - 9, -1):
        decoded = decode_selected(pm[address], address)
        if decoded.get("kind") == "type17a" and decoded.get("ureg_code") == code:
            return {"kind": "immediate", "instruction": decoded}
        if (
            decoded.get("kind") == "type5a_register_transfer"
            and decoded.get("destination_ureg") == code
        ):
            return {"kind": "register", "instruction": decoded}
    return {"kind": "unresolved"}


def event_record_calls(pm: dict[int, int]) -> list[dict]:
    calls = []
    for address, word in sorted(pm.items()):
        decoded = decode_selected(word, address)
        if decoded.get("target") != EVENT_RECORD_INITIALIZER:
            continue
        calls.append(
            {
                "call": decoded,
                "r12_word0_source": register_source(pm, address, 12),
                "r8_callback_source": register_source(pm, address, 8),
                "r4_object_source": register_source(pm, address, 4),
            }
        )
    return calls


def analyze(data: bytes) -> dict:
    pm, dm = initialized_maps(data)
    path = "".join(chr(dm[address] & 0xFF) for address in range(*SOURCE_PATH))
    table = [dm[address] for address in range(*DISPATCH_TABLE)]
    adjacent = [dm[address] for address in range(*ADJACENT_FUNCTION_WORDS)]
    dispatcher_addresses = (
        0x8D8FC,
        0x8D8FD,
        0x8D8FF,
        0x8D900,
        0x8D901,
        0x8D902,
        0x8D903,
        0x8D904,
        0x8D905,
    )
    dispatcher = {
        f"0x{address:06x}": decode_selected(pm[address], address)
        for address in dispatcher_addresses
    }
    event_kind_dispatcher_addresses = (0x8D8BE, 0x8D8BF, 0x8D8C1, 0x8D8C2,
                                       0x8D8C3, 0x8D8C4, 0x8D8C5)
    event_kind_dispatcher = {
        f"0x{address:06x}": decode_selected(pm[address], address)
        for address in event_kind_dispatcher_addresses
    }
    path_refs = direct_references(pm, *SOURCE_PATH)
    path_calls = []
    for ref in path_refs:
        address = ref["instruction"]["address"]
        path_calls.append(
            {
                "path_load": ref["instruction"],
                "r8_immediate_before_path": decode_selected(pm[address - 1], address - 1),
                "next_call": decode_selected(pm[address + 1], address + 1),
            }
        )
    return {
        "format": "amplifi-tt-sharc-event-graph-v1",
        "image_sha256": hashlib.sha256(data).hexdigest(),
        "scope": "initialized SHARC loader PM/DM words only; no live execution",
        "initialized_word_counts": {"program_l48": len(pm), "data_l32": len(dm)},
        "source_path": {
            "start": SOURCE_PATH[0],
            "end_exclusive": SOURCE_PATH[1],
            "text": path,
            "direct_references": path_refs,
            "assert_like_call_sites": path_calls,
            "interpretation": (
                "the path and adjacent line-number immediates are passed to 0x8ca64; "
                "this attributes the nearby table to EventManager.c but does not name its ABI"
            ),
        },
        "adjacent_function_words": {
            "start": ADJACENT_FUNCTION_WORDS[0],
            "end_exclusive": ADJACENT_FUNCTION_WORDS[1],
            "values": adjacent,
            "direct_references": direct_references(pm, *ADJACENT_FUNCTION_WORDS),
        },
        "event_manager_object_construction": {
            "instructions": instruction_window(pm, *OBJECT_CONSTRUCTION_SPAN),
            "event_handler": EVENT_HANDLER,
            "event_kind_table": {
                "start": EVENT_KIND_TABLE[0],
                "end_exclusive": EVENT_KIND_TABLE[1],
                "entries": [dm[address] for address in range(*EVENT_KIND_TABLE)],
                "dispatcher": event_kind_dispatcher,
            },
            "interpretation": (
                "0x8dae4 loads the adjacent function table at 0xb34d4, and "
                "0x8dae6 passes handler 0x8d8a5 to 0x8d5f3; the handler first "
                "bounds R8 to five event kinds before entering its persistent parser"
            ),
        },
        "bounded_dispatch_table": {
            "start": DISPATCH_TABLE[0],
            "end_exclusive": DISPATCH_TABLE[1],
            "entries": table,
            "dispatcher": dispatcher,
            "interpretation": (
                "0x8d8ff loads a selector, 0x8d900 compares it unsigned with 12, "
                "0x8d901 rejects >=12, and 0x8d903..0x8d905 indexes and jumps through this table"
            ),
        },
        "event_record_initializer": {
            "address": EVENT_RECORD_INITIALIZER,
            "instructions": instruction_window(pm, *EVENT_RECORD_INITIALIZER_SPAN),
            "direct_calls": event_record_calls(pm),
            "interpretation": (
                "the initializer stores R12 at object+0 and R8 at object+8; "
                "the four call records are fixed structural registrations, not decoded app opcodes"
            ),
        },
        "conclusion": (
            "The 12-way table is structurally attributed to the EventManager handler. "
            "Its selector is persistent object field +115, while a separate preceding "
            "five-way table dispatches callback argument R8. This supports a parser-state "
            "interpretation, not a direct 0..11 LPC proxy-operation map. EventManager "
            "remains a candidate component of the application proxy path until the "
            "record payload consumed in state zero is traced to or away from LPC transport."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(analyze(args.image.read_bytes()), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
