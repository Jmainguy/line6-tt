#!/usr/bin/env python3
"""Recover the initialized SHARC application-proxy dispatch tables.

This is a pinned static analyzer for TT 2.61 image 4.  It proves the request
header split, the 34-entry operation table, and operation 0x20's bounded
12-entry query table.  It does not transmit a request or claim that a query
which returns the stock rate can change that rate.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from sharc_event_graph import initialized_maps, instruction_window
from sharc_transport_markers import IMAGE_SHA256, decode_selected


EVENT_MANAGER_CONSTRUCTION = (0x8F23E, 0x8F246)
APPLICATION_HEADER_DISPATCH = (0x8F291, 0x8F29C)
OPERATION_TABLE = (0xB7315, 0xB7337)
OPERATION_FALLBACK = 0x8F29C
OPERATION_20_HANDLER = 0x8F4AC
OPERATION_20_QUERY_DISPATCH = (0x8F4B9, 0x8F4C3)
OPERATION_20_QUERY_TABLE = (0xB7337, 0xB7343)
OPERATION_20_ERROR = 0x8F512
OPERATION_20_RATE_QUERY = 3
OPERATION_20_RATE_TARGET = 0x8F518


def _entry_records(dm: dict[int, int], first: int, end: int,
                   number_base: int = 1) -> list[dict[str, int]]:
    return [
        {
            "number": number_base + index,
            "table_address": address,
            "target": dm[address],
        }
        for index, address in enumerate(range(first, end))
    ]


def analyze(data: bytes) -> dict[str, object]:
    pm, dm = initialized_maps(data)
    operation_entries = _entry_records(dm, *OPERATION_TABLE)
    query_entries = _entry_records(dm, *OPERATION_20_QUERY_TABLE)

    construction = instruction_window(pm, *EVENT_MANAGER_CONSTRUCTION)
    header = instruction_window(pm, *APPLICATION_HEADER_DISPATCH)
    query_dispatch = instruction_window(pm, *OPERATION_20_QUERY_DISPATCH)
    rate_load = decode_selected(pm[OPERATION_20_RATE_TARGET], OPERATION_20_RATE_TARGET)

    # Keep the semantic result fail-closed behind exact instruction/table facts.
    by_address = {item["address"]: item for item in header}
    if not (
        by_address[0x8F291].get("direction") == "read"
        and by_address[0x8F291].get("ureg_name") == "R1"
        and by_address[0x8F292].get("operation") == "LSHIFT"
        and by_address[0x8F292].get("shift") == -24
        and by_address[0x8F293].get("operation") == "DEC"
        and by_address[0x8F294].get("immediate") == 34
        and by_address[0x8F295].get("operation") == "COMPU"
        and by_address[0x8F296].get("operation") == "FEXT"
        and by_address[0x8F296].get("bit") == 0
        and by_address[0x8F296].get("length") == 24
        and by_address[0x8F297].get("condition") == "GE"
        and by_address[0x8F297].get("target") == OPERATION_FALLBACK
        and by_address[0x8F299].get("immediate") == OPERATION_TABLE[0]
    ):
        raise ValueError("SHARC application proxy header dispatcher changed")

    query_by_address = {item["address"]: item for item in query_dispatch}
    if not (
        query_by_address[0x8F4B9].get("direction") == "read"
        and query_by_address[0x8F4BA].get("operation") == "DEC"
        and query_by_address[0x8F4BB].get("immediate") == 12
        and query_by_address[0x8F4BC].get("operation") == "COMPU"
        and query_by_address[0x8F4BE].get("condition") == "GE"
        and query_by_address[0x8F4BE].get("target") == OPERATION_20_ERROR
        and query_by_address[0x8F4C0].get("immediate") == OPERATION_20_QUERY_TABLE[0]
        and rate_load.get("ureg_name") == "I12"
        and rate_load.get("immediate") == 48000
        and query_entries[OPERATION_20_RATE_QUERY - 1]["target"]
        == OPERATION_20_RATE_TARGET
    ):
        raise ValueError("SHARC operation 0x20 query dispatcher changed")

    construction_by_address = {item["address"]: item for item in construction}
    if not (
        construction_by_address[0x8F23E].get("immediate") == 512
        and construction_by_address[0x8F23F].get("immediate") == 512
        and construction_by_address[0x8F240].get("immediate") == 0x2FE506
        and construction_by_address[0x8F241].get("immediate") == 0xB3322
        and construction_by_address[0x8F242].get("immediate") == 0xB7BB2
        and construction_by_address[0x8F243].get("target") == 0x8DAB0
    ):
        raise ValueError("SHARC EventManager transport construction changed")

    return {
        "format": "amplifi-tt-sharc-proxy-dispatch-v1",
        "image_sha256": hashlib.sha256(data).hexdigest(),
        "expected_image_sha256": IMAGE_SHA256,
        "scope": "initialized SHARC loader PM/DM words only; no live execution",
        "transport_construction": {
            "instructions": construction,
            "event_manager_constructor": 0x8DAB0,
            "stream_object": 0xB3322,
            "application_proxy_object": 0xB7BB2,
            "buffer_sizes": [512, 512],
            "interpretation": (
                "the application EventManager is constructed over the initialized "
                "stream object previously connected to the SPI transport"
            ),
        },
        "request_header_dispatch": {
            "instructions": header,
            "operation_encoding": "top 8 bits, one-based",
            "payload_word_count_encoding": "low 24 bits",
            "bounded_operations": [1, 34],
            "fallback_target": OPERATION_FALLBACK,
        },
        "operation_table": {
            "start": OPERATION_TABLE[0],
            "end_exclusive": OPERATION_TABLE[1],
            "entries": operation_entries,
            "distinct_handlers": sorted({item["target"] for item in operation_entries}),
            "fallback_operations_within_table": [
                item["number"]
                for item in operation_entries
                if item["target"] == OPERATION_FALLBACK
            ],
            "operations_above_34": "take the same generic/fallback path",
        },
        "operation_0x20_query": {
            "operation": 0x20,
            "handler": OPERATION_20_HANDLER,
            "dispatcher_instructions": query_dispatch,
            "selector_encoding": "first payload word, one-based",
            "bounded_queries": [1, 12],
            "error_target": OPERATION_20_ERROR,
            "table_start": OPERATION_20_QUERY_TABLE[0],
            "table_end_exclusive": OPERATION_20_QUERY_TABLE[1],
            "entries": query_entries,
            "sample_rate_query": {
                "query": OPERATION_20_RATE_QUERY,
                "target": OPERATION_20_RATE_TARGET,
                "literal_load": rate_load,
                "returned_value": 48000,
            },
        },
        "request_specimen": {
            "header_word": 0x20000001,
            "request_id": "caller allocated, nonzero",
            "payload_words": [3],
            "expected_reply_payload_words": [48000],
            "status": "static prediction; not yet sent live",
        },
        "conclusion": (
            "The SHARC application proxy dispatcher uses the same top-byte operation "
            "and low-24-bit word-count request header recovered from the LPC builder. "
            "Operation 0x20 query 3 reaches an exact literal 48000 load into the shared "
            "reply path. This proves a stock sample-rate query, not a sample-rate setter."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(analyze(args.image.read_bytes()), indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
