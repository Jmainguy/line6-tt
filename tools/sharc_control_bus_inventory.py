#!/usr/bin/env python3
"""Inventory every statically visible SHARC SPI/TWI control-bus reference."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from analyze_firmware_corpus import SHARC_TAGS, sharc_boot_stream
from sharc_transport_markers import decode_selected, unpack_l48


STOCK_SHA256 = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"

REGISTERS = {
    0x1000: "SPICTL", 0x1001: "SPIFLG", 0x1002: "SPISTAT",
    0x1003: "TXSPI", 0x1004: "RXSPI", 0x1005: "SPIBAUD",
    0x1006: "RXSPI_SHADOW", 0x1080: "IISPI", 0x1081: "IMSPI",
    0x1082: "CSPI", 0x1083: "CPSPI", 0x1084: "SPIDMAC",
    0x2800: "SPICTLB", 0x2801: "SPIFLGB", 0x2802: "SPISTATB",
    0x2803: "TXSPIB", 0x2804: "RXSPIB", 0x2805: "SPIBAUDB",
    0x2806: "RXSPIB_SHADOW", 0x2880: "IISPIB", 0x2881: "IMSPIB",
    0x2882: "CSPIB", 0x2883: "CPSPIB", 0x2884: "SPIDMACB",
    0x4400: "TWIDIV", 0x4404: "TWIMITR", 0x4408: "TWISCTL",
    0x440C: "TWISSTAT", 0x4410: "TWISADDR", 0x4414: "TWIMCTL",
    0x4418: "TWIMSTAT", 0x441C: "TWIMADDR", 0x4420: "TWIIRPTL",
    0x4424: "TWIIMASK", 0x4428: "TWIFIFOCTL", 0x442C: "TWIFIFOSTAT",
    0x4480: "TXTWI8", 0x4484: "TXTWI16", 0x4488: "RXTWI8",
    0x448C: "RXTWI16",
}


def _family(address: int) -> str:
    if 0x1000 <= address <= 0x1084:
        return "SPI-A"
    if 0x2800 <= address <= 0x2884:
        return "SPI-B"
    return "TWI"


def inventory(image: bytes, *, require_stock: bool = True) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if require_stock and digest != STOCK_SHA256:
        raise ValueError("expected exact stock SHARC image 4")

    direct: list[dict[str, object]] = []
    constructors: list[dict[str, object]] = []
    for stream in sharc_boot_stream(image)["streams"]:
        for block in stream["blocks"]:
            if SHARC_TAGS[block["tag"]][1] != 6:
                continue
            start = block["header_offset"] + 12
            raw = image[start:start + block["stored_payload_bytes"]]
            for index, word in enumerate(unpack_l48(raw, block["word_count"])):
                decoded = decode_selected(word, block["target"] + index)
                address = decoded.get("direct_address")
                if decoded.get("kind") == "type10a_direct_move" and address in REGISTERS:
                    direct.append({
                        "instruction_address": decoded["address"],
                        "register_address": address,
                        "register_name": REGISTERS[address],
                        "family": _family(address),
                        "direction": decoded["direction"],
                        "ureg_name": decoded["ureg_name"],
                    })
                immediate = decoded.get("immediate")
                if immediate in REGISTERS:
                    constructors.append({
                        "instruction_address": decoded["address"],
                        "register_address": immediate,
                        "register_name": REGISTERS[immediate],
                        "family": _family(immediate),
                        "kind": decoded["kind"],
                        "ureg_name": decoded.get("ureg_name"),
                    })

    def counts(items: list[dict[str, object]]) -> dict[str, int]:
        return {name: sum(item["family"] == name for item in items)
                for name in ("SPI-A", "SPI-B", "TWI")}

    return {
        "format": "amplifi-tt-sharc-control-bus-inventory-v1",
        "image_sha256": digest,
        "register_source": "ADSP-214xx SHARC Processor Hardware Reference Rev 1.1, Appendix B",
        "direct_accesses": direct,
        "exact_address_constructors": constructors,
        "direct_counts": counts(direct),
        "constructor_counts": counts(constructors),
        "limitations": [
            "only initialized L48 instructions are executable-decoded",
            "computed addresses not first materialized as an exact register immediate are not excluded",
            "SPI pin routing and board-level chip selects require separate SRU/DPI correlation",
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
