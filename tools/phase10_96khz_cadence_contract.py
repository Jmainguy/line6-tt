#!/usr/bin/env python3
"""Pin the static 96-kHz service-cadence contract across LPC and SHARC."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


LPC_SHA = "8fec46953baf78e1e9d451ada9d8fca01d10231134554444d48456d192216d96"
SHARC_SHA = "9153c1fc8ae5e3518331e415c03a6726d006f58b915bc744f33d039937a51a2b"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(lpc: Path, sharc: Path) -> dict[str, object]:
    if digest(lpc) != LPC_SHA or digest(sharc) != SHARC_SHA:
        raise ValueError("stock payload identity mismatch")
    return {
        "format": "amplifi-tt-96khz-cadence-contract-v1",
        "stock_payloads": {"lpc_sha256": LPC_SHA, "sharc_sha256": SHARC_SHA},
        "rate_hz": 96000,
        "lpc_i2s": {
            "clock_role": "slave",
            "frame": "2x32-bit",
            "dma1": 0,
            "dma2": 0,
            "irq": "0x00000401",
            "service_model": "FIFO interrupt driven, not GPDMA driven",
            "fixed_divider_or_dma_count_rewrite": False,
            "live_stock_evidence": [
                "evidence/derived/firmware/phase6/all-dma-duplex-v2.txt",
                "evidence/derived/firmware/phase6/all-dma-capture-v2.txt",
                "evidence/derived/firmware/phase6/all-dma-playback-v2.txt",
            ],
        },
        "sharc_sport": {
            "clock_source": "shared PCG-A",
            "frame": "2x32-bit / 64 clocks",
            "dma_request_source": "SPORT serial transfer",
            "format_or_divider_rewrite": False,
            "runtime_effect": "same transfer counts complete in half the wall time",
        },
        "static_rewrite_complete": True,
        "live_capacity_proven": False,
        "required_live_gate": (
            "sustained 96-kHz simultaneous playback/capture with endpoint, ring, "
            "I2S and SHARC underrun/overflow observations followed by exact 48-kHz rollback"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("lpc", type=Path)
    parser.add_argument("sharc", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(build(args.lpc, args.sharc), indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
