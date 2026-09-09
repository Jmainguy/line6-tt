#!/usr/bin/env python3
"""Derive bounded alternate-rate USB-buffer placements from stock geometry."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_usb_sram import analyze as usb_sram_inventory  # noqa: E402

STOCK_DECODED_SHA256 = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
GAPS = ((0x2000D480, 0x2000D800), (0x2000D880, 0x2000DC00))
STARTS = (0x2000D480, 0x2000D880)
RATES = (96_000, 192_000)
EXPECTED_LITERAL_CANDIDATES = ((), (
    (14054, 0x1000C586, 0x2000DB01),
    (56928, 0x100801D8, 0x2000DB0C),
    (81912, 0x10086370, 0x2000DB6F),
    (83964, 0x10086B74, 0x2000DB34),
))


def packet_ceiling(rate: int) -> int:
    return (rate // 8_000 + 1) * 8


def analyze(stock_decoded: bytes) -> dict[str, object]:
    if hashlib.sha256(stock_decoded).hexdigest() != STOCK_DECODED_SHA256:
        raise ValueError("unexpected stock decoded image 0")
    inventory = usb_sram_inventory(stock_decoded)
    leads = inventory["priority_audit_leads"]
    observed = [(lead["start"], lead["end"]) for lead in leads]
    literal_candidates = tuple(tuple(
        (item["file_offset"], item["runtime"], item["value"])
        for item in lead["literal_candidates"]) for lead in leads)
    if observed != list(GAPS) or literal_candidates != EXPECTED_LITERAL_CANDIDATES:
        raise ValueError("USB SRAM lead geometry or literal inventory changed")

    modes = {}
    for rate in RATES:
        stride = packet_ceiling(rate)
        size = 4 * stride
        pools = []
        for role, start, (_, gap_end) in zip(("capture", "playback"), STARTS, GAPS):
            end = start + size
            if end > gap_end:
                raise ValueError(f"{rate} {role} pool does not fit")
            pools.append({"role": role, "start": start, "end": end,
                          "bytes": size, "stride_bytes": stride,
                          "tail_guard_bytes": gap_end - end})
        modes[str(rate)] = {"rate_hz": rate, "pools": pools}

    return {
        "format": "amplifi-tt-lpc-usb-buffer-placement-v1",
        "stock_decoded_sha256": STOCK_DECODED_SHA256,
        "implementation_order": list(RATES),
        "candidate_modes": modes,
        "static_fit_proven": True,
        "literal_candidates": [list(items) for items in EXPECTED_LITERAL_CANDIDATES],
        "runtime_ownership_proven": False,
        "placement_authorized": False,
        "next_gate": (
            "Acquire both complete ranges repeatedly during simultaneous stock USB playback/capture, "
            "then use a rollback-journaled volatile sentinel test before redirecting any descriptor."
        ),
        "caveats": inventory["caveats"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("stock_decoded", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.stock_decoded.read_bytes()), indent=2,
                          sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_text(rendered)
        temporary.replace(args.output)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
