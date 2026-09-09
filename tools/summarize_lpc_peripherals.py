#!/usr/bin/env python3
"""Summarize firmware MMIO references using the LPC18xx authoritative map."""

from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re

INPUT = Path("evidence/derived/firmware/phase6-lpc-peripheral-xrefs.txt")
OUTPUT = Path("evidence/derived/firmware/phase6-lpc-peripheral-summary.json")

# UM10430 Rev. 3.1, Figure 4. Half-open address ranges are deliberately narrow.
PERIPHERALS = (
    (0x40002000, 0x40003000, "GPDMA"),
    (0x40003000, 0x40004000, "SPIFI"),
    (0x40004000, 0x40005000, "SDMMC"),
    (0x40005000, 0x40006000, "EMC"),
    (0x40006000, 0x40007000, "USB0"),
    (0x40043000, 0x40044000, "CREG"),
    (0x40050000, 0x40051000, "CGU"),
    (0x40051000, 0x40052000, "CCU1"),
    (0x40052000, 0x40053000, "CCU2"),
    (0x40053000, 0x40054000, "RGU"),
    (0x40081000, 0x40082000, "USART0"),
    (0x40082000, 0x40083000, "UART1"),
    (0x40083000, 0x40084000, "SSP0"),
    (0x40086000, 0x40087000, "SCU"),
    (0x400A0000, 0x400A1000, "MCPWM"),
    (0x400A1000, 0x400A2000, "I2C0"),
    (0x400A2000, 0x400A3000, "I2S0"),
    (0x400A3000, 0x400A4000, "I2S1"),
    (0x400C1000, 0x400C2000, "USART2"),
    (0x400C2000, 0x400C3000, "USART3"),
    (0x400C5000, 0x400C6000, "SSP1"),
    (0x400E1000, 0x400E2000, "DAC"),
    (0x400E3000, 0x400E4000, "ADC0"),
    (0x400E4000, 0x400E5000, "ADC1"),
    (0x400F6000, 0x400F7000, "GPIO"),
)
LINE = re.compile(
    r"to=([0-9a-fA-F]+) from=([0-9a-fA-F]+) type=([^ ]+) .* function=(.*)$"
)


def classify(address: int) -> str | None:
    for start, end, name in PERIPHERALS:
        if start <= address < end:
            return name
    return None


def summarize(text: str) -> dict[str, object]:
    entries: dict[str, dict[str, object]] = defaultdict(
        lambda: {"references": 0, "reads": 0, "writes": 0, "functions": set(), "addresses": set()}
    )
    unmatched: set[int] = set()
    for line in text.splitlines():
        if line.startswith("====="):
            break
        match = LINE.match(line)
        if not match:
            continue
        target = int(match.group(1), 16)
        name = classify(target)
        if name is None:
            unmatched.add(target)
            continue
        item = entries[name]
        item["references"] += 1
        ref_type = match.group(3)
        if ref_type == "READ": item["reads"] += 1
        if ref_type == "WRITE": item["writes"] += 1
        function = match.group(4)
        if function != "null": item["functions"].add(function)
        item["addresses"].add(f"0x{target:08x}")
    encoded = {}
    for name, item in sorted(entries.items()):
        encoded[name] = {
            "references": item["references"],
            "reads": item["reads"],
            "writes": item["writes"],
            "functions": sorted(item["functions"]),
            "addresses": sorted(item["addresses"]),
        }
    return {
        "format": "line6-tt-lpc18xx-peripheral-reference-summary-v1",
        "source": str(INPUT),
        "map_authority": "NXP UM10430 Rev. 3.1 Figure 4",
        "peripherals": encoded,
        "unmatched_addresses": [f"0x{x:08x}" for x in sorted(unmatched)],
        "scope": "Static direct instruction references only; absence is not proof of unused hardware.",
    }


def main() -> None:
    result = summarize(INPUT.read_text())
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
