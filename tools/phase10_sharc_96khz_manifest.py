#!/usr/bin/env python3
"""Build the resolved SHARC portion of the coherent 96-kHz manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from phase10_sharc_rate_manifest import manifest as rate_analyze
from sharc_proxy_dispatch import analyze as proxy_analyze


def analyze(image: bytes) -> dict[str, object]:
    rate = rate_analyze(image)
    proxy = proxy_analyze(image)
    load = proxy["operation_0x20_query"]["sample_rate_query"]["literal_load"]
    if load["address"] != 0x8F518 or load["word"] != "0f1c0000bb80":
        raise ValueError("stock SHARC rate-query load changed")
    candidate = rate["modes"]["96000"]
    return {
        "format": "amplifi-tt-sharc-96khz-manifest-v1",
        "image_sha256": rate["image_sha256"],
        "rate_hz": 96000,
        "pcg_a": {
            "register_values": {
                "PCG_CTLA0": candidate["pcg_ctla0"],
                "PCG_CTLA1": candidate["pcg_ctla1"],
                "PCG_PW1": candidate["pcg_pw1"],
            },
            "load_write_sites": rate["registers"],
        },
        "application_rate_query": {
            "pm_address": "0x0008f518",
            "expected_instruction_word": "0f1c0000bb80",
            "replacement_instruction_word": "0f1c00017700",
            "register": "I12",
            "stock_value": 48000,
            "replacement_value": 96000,
            "same_size": True,
        },
        "sport_contract": {
            "slots": 2,
            "bits_per_slot": 32,
            "serial_clocks_per_frame": 64,
            "clock_source": "shared PCG-A clock/frame sync through SRU",
            "format_rewrite_required": False,
            "reason": "96 kHz doubles PCG cadence while preserving the exact two-slot 64-clock frame",
            "dma_service_cadence_proven": False,
        },
        "resolved_sharc_static_rewrites_complete": True,
        "coherent_transition_complete": False,
        "remaining_dependencies": [
            "prove doubled SPORT/DMA and LPC callback cadence under sustained duplex load",
            "resolve and program CS4272/CS4392 double-speed mode",
            "sequence USB quiesce, converter, PCG, endpoints and restart atomically",
            "retain exact stock 48-kHz rollback",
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
