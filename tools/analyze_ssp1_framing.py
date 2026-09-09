#!/usr/bin/env python3
"""Resolve SSP transport literals using the verified loader-element mapping."""
import hashlib
import json
from pathlib import Path
import struct

from amplifi_loader_elements import parse_primary_elements

STOCK_SHA = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
LITERALS = {
    "transport_object": 0x1000ECA4,
    "worker_thumb": 0x1000ECA8,
    "rx_callback_thumb": 0x10011604,
    "tx_callback_thumb": 0x10011608,
    "rx_header": 0x1001148C,
    "rx_trailer": 0x10011490,
    "rx_alternative_marker": 0x10011494,
    "initial_header": 0x10011698,
    "initial_trailer": 0x1001169C,
    "tx_header": 0x100118DC,
    "tx_trailer": 0x100118E0,
}


def analyze(image: bytes) -> dict:
    if hashlib.sha256(image).hexdigest() != STOCK_SHA:
        raise ValueError("expected pinned stock image 0")
    elements = parse_primary_elements(image)
    result = {}
    for name, address in LITERALS.items():
        element = next(e for e in elements if e.destination <= address and address + 4 <= e.runtime_end)
        offset = element.file_offset_for_runtime(address)
        result[name] = {
            "literal_runtime": f"0x{address:08x}",
            "file_offset": f"0x{offset:x}",
            "value": f"0x{struct.unpack_from('<I', image, offset)[0]:08x}",
        }
    return {"source_sha256": STOCK_SHA, "literals": result,
            "scope": "Static literals only; live frame bytes and board endpoint unverified."}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    result = analyze((root / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes())
    destination = root / "evidence/derived/firmware/phase6/ssp1-framing-static.json"
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
