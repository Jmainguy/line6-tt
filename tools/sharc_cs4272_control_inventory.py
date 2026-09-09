#!/usr/bin/env python3
"""Inventory literal CS4272 control transactions in SHARC image 4.

Board photographs identify U8 conclusively as CS4272-CZZ. A negative result
still excludes only literal, packed transactions in initialized L32 data and
immediates recognized by the bounded L48 decoder. It does not exclude values
assembled at runtime, indirect DMA buffers, or bit-banged control.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from analyze_firmware_corpus import sharc_boot_stream
from sharc_transport_markers import decode_selected, unpack_l48


STOCK_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"

# CS4272 DS593F2: SPI write address 0x20; I2C write address is 0x90/0x92
# according to AD0. Register 7 contains LOOP (bit 4), CPEN (bit 1), PDN (bit 0).
# Values below cover control-port enable, recommended CPEN+PDN entry, and the
# corresponding loopback forms.  Each marker is a complete 3-byte write.
TRANSACTIONS = {
    "spi_reg7_cpen": 0x200702,
    "spi_reg7_cpen_pdn": 0x200703,
    "spi_reg7_loop_cpen": 0x200712,
    "spi_reg7_loop_cpen_pdn": 0x200713,
    "i2c_ad0_0_reg7_cpen": 0x900702,
    "i2c_ad0_0_reg7_cpen_pdn": 0x900703,
    "i2c_ad0_0_reg7_loop_cpen": 0x900712,
    "i2c_ad0_0_reg7_loop_cpen_pdn": 0x900713,
    "i2c_ad0_1_reg7_cpen": 0x920702,
    "i2c_ad0_1_reg7_cpen_pdn": 0x920703,
    "i2c_ad0_1_reg7_loop_cpen": 0x920712,
    "i2c_ad0_1_reg7_loop_cpen_pdn": 0x920713,
}


def inventory(image: bytes, *, require_stock: bool = True) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if require_stock and digest != STOCK_SHA256:
        raise ValueError("expected exact stock SHARC image 4")

    by_value = {value: [] for value in TRANSACTIONS.values()}
    for stream in sharc_boot_stream(image)["streams"]:
        for block in stream["blocks"]:
            start = block["header_offset"] + 12
            if block["name"] == "INIT_L32":
                raw = image[start:start + block["payload_bytes"]]
                words = struct.unpack(f">{block['word_count']}I", raw)
                for index, word in enumerate(words):
                    value = word & 0xFFFFFF
                    if value in by_value:
                        by_value[value].append({
                            "space": "INIT_L32 low24",
                            "address": block["target"] + index,
                            "container": f"0x{word:08x}",
                        })
            elif block["name"] == "INIT_L48":
                raw = image[start:start + block["stored_payload_bytes"]]
                for index, word in enumerate(unpack_l48(raw, block["word_count"])):
                    decoded = decode_selected(word, block["target"] + index)
                    immediate = decoded.get("immediate")
                    if immediate is not None and (immediate & 0xFFFFFF) in by_value:
                        by_value[immediate & 0xFFFFFF].append({
                            "space": "decoded INIT_L48 immediate low24",
                            "address": block["target"] + index,
                            "instruction": decoded["word"],
                            "kind": decoded["kind"],
                            "immediate": f"0x{immediate:08x}",
                        })

    hits = {name: by_value[value] for name, value in TRANSACTIONS.items()}
    return {
        "format": "amplifi-tt-sharc-cs4272-control-inventory-v1",
        "image_sha256": digest,
        "component": "U8 CS4272-CZZ",
        "component_identity_confirmed": True,
        "scope": (
            "exact packed 3-byte register-7 transactions in INIT_L32 low 24 bits "
            "and recognized INIT_L48 instruction immediates"
        ),
        "limitations": [
            "computed, split-byte, copied, indirect-DMA, bit-banged, and boot-kernel transactions are not excluded",
            "photographs show routed control-pin traces but do not prove their far endpoint or bus ownership",
        ],
        "hits": hits,
        "present": [name for name, entries in hits.items() if entries],
        "absent": [name for name, entries in hits.items() if not entries],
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
