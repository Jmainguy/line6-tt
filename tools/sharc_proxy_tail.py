#!/usr/bin/env python3
"""Pin SHARC application-proxy operations 0x21 and 0x22.

The analyzer is deliberately structural. It proves the accepted operation-33
selector branches, their DITCTL bit helpers, selector 13's scalar-cache entry,
and operation-34's global-state exchange. It does not transmit a request.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from sharc_event_graph import initialized_maps, instruction_window
from sharc_transport_markers import IMAGE_SHA256, decode_selected


OP21_HANDLER = (0x8F4C3, 0x8F4FD)
OP22_HANDLER = (0x8F4FD, 0x8F510)
DIT_SET = (0x8CBE6, 0x8CBEA)
DIT_CLEAR = (0x8CBED, 0x8CBF1)
SELECTOR_13_SCALAR_ENTRY = (0x9050C, 0x9051A)
DITCTL = 0x24A0
SELECTOR_13_SCALAR_CACHE = 0xB7C91


def analyze(data: bytes) -> dict[str, object]:
    pm, dm = initialized_maps(data)
    op21 = instruction_window(pm, *OP21_HANDLER)
    op22 = instruction_window(pm, *OP22_HANDLER)
    dit_set = instruction_window(pm, *DIT_SET)
    dit_clear = instruction_window(pm, *DIT_CLEAR)
    selector_13 = instruction_window(pm, *SELECTOR_13_SCALAR_ENTRY)
    by = {
        item["address"]: item
        for item in op21 + op22 + dit_set + dit_clear + selector_13
    }

    if not (
        by[0x8F4D2].get("direction") == "read"
        and by[0x8F4D3].get("operation") == "LSHIFT"
        and by[0x8F4D3].get("shift") == -7
        and by[0x8F4D4].get("condition") == "SZ"
        and by[0x8F4D4].get("target") == 0x8F4F3
        and by[0x8F4D5].get("operation") == "BTGL"
        and by[0x8F4D5].get("bit") == 7
        and by[0x8F4D6].get("condition") == "SZ"
        and by[0x8F4D6].get("target") == 0x8F4ED
        and by[0x8F4D7].get("immediate") == 0x81
        and by[0x8F4D9].get("condition") == "EQ"
        and by[0x8F4D9].get("target") == 0x8F4E7
        and by[0x8F4DA].get("immediate") == 0x82
        and by[0x8F4DD].get("condition") == "EQ"
        and by[0x8F4DD].get("target") == 0x8F4E1
        and by[0x8F4F3].get("immediate") == 13
        and by[0x8F4F5].get("condition") == "NE"
        and by[0x8F4F6].get("immediate") == 0xFFFFFFFD
        and by[0x8F4F9].get("target") == 0x9050C
    ):
        raise ValueError("SHARC operation 0x21 selector structure changed")

    if not (
        by[0x8CBE6].get("direct_address") == DITCTL
        and by[0x8CBE6].get("direction") == "read"
        and by[0x8CBE7].get("operation") == "BSET"
        and by[0x8CBE7].get("bit") == 0
        and by[0x8CBE8].get("direct_address") == DITCTL
        and by[0x8CBE8].get("direction") == "write"
        and by[0x8CBED].get("direct_address") == DITCTL
        and by[0x8CBED].get("direction") == "read"
        and by[0x8CBEE].get("operation") == "BCLR"
        and by[0x8CBEE].get("bit") == 0
        and by[0x8CBEF].get("direct_address") == DITCTL
        and by[0x8CBEF].get("direction") == "write"
    ):
        raise ValueError("SHARC DITCTL bit helpers changed")

    if not (
        by[0x8F4F8].get("direction") == "read"
        and by[0x8F4F8].get("ureg_name") == "R4"
        and by[0x8F4F8].get("signed_modifier") == -76
        and by[0x8F4F9].get("target") == SELECTOR_13_SCALAR_ENTRY[0]
        and by[0x9050E].get("source_ureg_name") == "R4"
        and by[0x9050E].get("destination_ureg_name") == "R15"
        and by[0x90519].get("direction") == "write"
        and by[0x90519].get("ureg_name") == "R15"
        and by[0x90519].get("direct_address") == SELECTOR_13_SCALAR_CACHE
    ):
        raise ValueError("SHARC operation 0x21 selector-13 scalar path changed")

    selector_13_initial_raw = dm[SELECTOR_13_SCALAR_CACHE]
    selector_13_initial_float = struct.unpack(">f", selector_13_initial_raw.to_bytes(4, "big"))[0]
    if selector_13_initial_raw != 0x42F00000 or selector_13_initial_float != 120.0:
        raise ValueError("SHARC selector-13 scalar-cache initializer changed")

    if not (
        by[0x8F50A].get("direct_address") == 0xB40DE
        and by[0x8F50A].get("direction") == "read"
        and by[0x8F50C].get("direction") == "read"
        and by[0x8F50F].get("immediate") == 3
    ):
        raise ValueError("SHARC operation 0x22 state exchange changed")

    return {
        "format": "amplifi-tt-sharc-proxy-tail-v1",
        "image_sha256": hashlib.sha256(data).hexdigest(),
        "expected_image_sha256": IMAGE_SHA256,
        "scope": "initialized SHARC loader PM words only; no live execution",
        "operation_0x21": {
            "handler": OP21_HANDLER[0],
            "instructions": op21,
            "accepted_selector_shapes": [0x80, 0x81, 0x82, 13],
            "selector_0x80_target": 0x8F4ED,
            "selector_0x81_target": 0x8F4E7,
            "selector_0x82_target": 0x8F4E1,
            "selector_13_target": 0x9050C,
            "other_selector_error": -3,
            "interpretation": (
                "0x80 and 0x82 reach a DITCTL bit-0 clear helper, 0x81 reaches "
                "the paired bit-0 set helper; selector 13 instead forwards a "
                "32-bit scalar to 0x9050c"
            ),
        },
        "ditctl_helpers": {
            "register": DITCTL,
            "set_bit_0": dit_set,
            "clear_bit_0": dit_clear,
        },
        "selector_13_scalar_path": {
            "handler_argument_load": by[0x8F4F8],
            "entry": SELECTOR_13_SCALAR_ENTRY[0],
            "entry_instructions": selector_13,
            "cache_address": SELECTOR_13_SCALAR_CACHE,
            "initialized_raw": selector_13_initial_raw,
            "initialized_ieee754_binary32": selector_13_initial_float,
            "interpretation": (
                "the handler forwards one payload-derived 32-bit word unchanged; "
                "0x9050c caches that word over an initialized binary32 120.0 "
                "value before entering a larger internal fan-out path. Tempo/BPM "
                "is the strongest application inference, but remains an inference."
            ),
        },
        "operation_0x22": {
            "handler": OP22_HANDLER[0],
            "instructions": op22,
            "global_state_word": 0xB40DE,
            "interpretation": (
                "the handler exchanges one payload word with global state and the "
                "shared response path; its application meaning is unresolved"
            ),
        },
        "conclusion": (
            "Operation 0x21 is a bounded mixed-control path: three selectors "
            "control DITCTL bit 0 and selector 13 updates a scalar initialized to "
            "binary32 120.0. It is not a generic sample-rate setter. Operation "
            "0x22 remains an unresolved startup/state exchange and cannot be "
            "treated as a rate setter."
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
