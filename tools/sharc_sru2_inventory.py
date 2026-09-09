#!/usr/bin/env python3
"""Inventory statically visible ADSP-21489 SRU2/DPI accesses in image 4."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from analyze_firmware_corpus import SHARC_TAGS, sharc_boot_stream
from sharc_transport_markers import decode_selected, unpack_l48


STOCK_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"
MANUAL_SHA256 = "a9534d75e8946af83d5c9e250bb7e212224786b56977d6fec90d88e178f034dc"
REGISTERS = {
    **{0x1C00 + i: f"SRU2_INPUT{i}" for i in range(6)},
    **{0x1C10 + i: f"SRU2_PIN{i}" for i in range(3)},
    **{0x1C20 + i: f"SRU2_PBEN{i}" for i in range(3)},
}


def inventory(image: bytes, *, require_stock: bool = True) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if require_stock and digest != STOCK_SHA256:
        raise ValueError("expected exact stock SHARC image 4")

    decoded: list[dict[str, object]] = []
    for stream in sharc_boot_stream(image)["streams"]:
        for block in stream["blocks"]:
            if SHARC_TAGS[block["tag"]][1] != 6:
                continue
            start = block["header_offset"] + 12
            raw = image[start:start + block["stored_payload_bytes"]]
            decoded.extend(
                decode_selected(word, block["target"] + index)
                for index, word in enumerate(unpack_l48(raw, block["word_count"]))
            )

    direct = []
    constructors = []
    for insn in decoded:
        address = insn.get("direct_address")
        if insn.get("kind") == "type10a_direct_move" and address in REGISTERS:
            direct.append({
                "instruction_address": insn["address"],
                "register_address": address,
                "register_name": REGISTERS[address],
                "direction": insn["direction"],
                "ureg_name": insn["ureg_name"],
            })
        immediate = insn.get("immediate")
        if immediate in REGISTERS:
            constructors.append({
                "instruction_address": insn["address"],
                "register_address": immediate,
                "register_name": REGISTERS[immediate],
                "kind": insn["kind"],
                "ureg_name": insn.get("ureg_name"),
            })

    rmw = None
    by_address = {insn["address"]: insn for insn in decoded}
    if [by_address.get(a, {}).get("word") for a in range(0x8E645, 0x8E649)] == [
        "100200001c12", "0f01fffc0fff", "707e07840221", "110200001c12"
    ]:
        mask = by_address[0x8E646]["immediate"]
        rmw = {
            "first_instruction": 0x8E645,
            "last_instruction": 0x8E648,
            "register": "SRU2_PIN2",
            "mask": mask,
            "cleared_bits": [bit for bit in range(32) if not (mask >> bit) & 1],
            "field": "DPI13 output-source selector",
            "field_width_bits": 6,
            "effect": "clear selector to zero; other SRU2_PIN2 fields preserved",
        }

    return {
        "format": "amplifi-tt-sharc-sru2-inventory-v1",
        "image_sha256": digest,
        "hardware_manual_sha256": MANUAL_SHA256,
        "direct_accesses": direct,
        "exact_address_constructors": constructors,
        "recognized_rmw": rmw,
        "conclusion": (
            "The sole direct SRU2 operation clears DPI13's output selector. "
            "It does not establish the SPI routes or converter chip selects."
        ),
        "limitations": [
            "computed and indirect SRU2 addresses are not excluded",
            "boot-kernel routing before initialized application code is not represented",
            "a DPI route does not identify its board-level destination without net correlation",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(inventory(args.image.read_bytes()), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
