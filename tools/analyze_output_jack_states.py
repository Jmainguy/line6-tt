#!/usr/bin/env python3
"""Recover the TT 2.61 physical-jack state publication path.

This is deliberately a pinned, narrow decoder.  It does not treat the four
Root properties as output controls: stock code derives them from five GPIO
inputs and publishes four jack-presence bits to the DSP.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from amplifi_loader_elements import parse_primary_elements


STOCK_SHA256 = "3e4c606667107cf013d642cec9cdc215d724ceeafa6366edf62041591985157e"
POLL_ADDRESS = 0x1008110C
BITMASK_GETTER_ADDRESS = 0x10081330
EVENT_CONSUMER_ADDRESS = 0x100859CC
GPIO_TABLE_ADDRESS = 0x140100BA

# These exact Thumb wrappers forward (Root service, property key, typed bit)
# to the common stock setter at 0x1008800c.
PROPERTY_WRAPPERS = {
    0x100882FC: ("Headphone", 0x261),
    0x10088308: ("Ampout", 0x39B),
    0x10088314: ("MainOutR", 0x39A),
    0x10088320: ("MainOutL", 0x399),
}

# Event selector -> physical GPIO bit -> property wrapper.  Selector zero is
# polled but is not published through this four-property consumer.
PUBLISHED = (
    (1, 0x02, 0x10088308),
    (2, 0x04, 0x10088314),
    (3, 0x08, 0x10088320),
    (4, 0x10, 0x100882FC),
)


def _runtime_bytes(image: bytes, address: int, length: int) -> bytes:
    for element in parse_primary_elements(image):
        if element.destination <= address and address + length <= element.runtime_end:
            start = element.data_offset + address - element.destination
            return image[start : start + length]
    secondary_start = struct.unpack_from("<I", image, 4)[0]
    secondary_base = struct.unpack_from("<I", image, 0x2C)[0]
    offset = secondary_start + address - secondary_base
    if address >= secondary_base and offset + length <= len(image):
        return image[offset : offset + length]
    raise ValueError(f"runtime range 0x{address:08x}+0x{length:x} is absent")


def analyze(image: bytes) -> dict[str, object]:
    digest = hashlib.sha256(image).hexdigest()
    if digest != STOCK_SHA256:
        raise ValueError("expected pinned stock TT 2.61 image 0")

    getter = _runtime_bytes(image, BITMASK_GETTER_ADDRESS, 12)
    if getter != bytes.fromhex("014b1868704700bf042a0010"):
        raise ValueError("jack-state bitmask getter changed")
    bitmask_address = struct.unpack_from("<I", getter, 8)[0]

    poll = _runtime_bytes(image, POLL_ADDRESS, 0x50)
    # Exact stock loop: event class 2, selectors 0..4, transition 6 on a new
    # asserted GPIO and 7 on a newly cleared GPIO.
    required_poll_fragments = (
        bytes.fromhex("0223"),       # movs r3,#2 -- event class
        bytes.fromhex("0024"),       # selector starts at zero
        bytes.fromhex("0623"),       # asserted transition
        bytes.fromhex("0723"),       # cleared transition
        bytes.fromhex("0134052c"),   # increment and stop after selector 4
    )
    if not all(fragment in poll for fragment in required_poll_fragments):
        raise ValueError("jack GPIO poll loop no longer matches the pinned contract")

    consumer = _runtime_bytes(image, EVENT_CONSUMER_ADDRESS, 0x50)
    # The table branch maps selectors 1..4 to masks/wrappers in PUBLISHED.
    if hashlib.sha256(consumer).hexdigest() != (
        "840a258bacac03bc2cb0d03c184edafee38209fa2b52d2f508a3f7814a7e7937"
    ):
        raise ValueError("jack-state event consumer changed")

    wrappers: list[dict[str, object]] = []
    for address, (name, key) in PROPERTY_WRAPPERS.items():
        body = _runtime_bytes(image, address, 12)
        expected = {
            0x261: "024640f261210020fff782be",
            0x39B: "024640f29b310020fff77cbe",
            0x39A: "024640f29a310020fff776be",
            0x399: "024640f299310020fff770be",
        }[key]
        if body.hex() != expected:
            raise ValueError(f"{name} Root wrapper changed")
        wrappers.append(
            {
                "name": name,
                "property_key": key,
                "wrapper_address": address,
                "root_service": 0,
                "common_typed_setter": 0x1008800C,
            }
        )

    gpio_raw = _runtime_bytes(image, GPIO_TABLE_ADDRESS, 10)
    gpio_pairs = [list(pair) for pair in struct.iter_unpack("BB", gpio_raw)]
    if gpio_pairs != [[0, 14], [0, 11], [1, 7], [1, 11], [2, 4]]:
        raise ValueError("jack-detect GPIO table changed")

    published = []
    for selector, mask, wrapper in PUBLISHED:
        name, key = PROPERTY_WRAPPERS[wrapper]
        published.append(
            {
                "selector": selector,
                "gpio_port": gpio_pairs[selector][0],
                "gpio_pin": gpio_pairs[selector][1],
                "bitmask": mask,
                "property": name,
                "property_key": key,
                "meaning": "physical-jack-presence mirror",
            }
        )

    return {
        "schema": "line6-tt-output-jack-state-v1",
        "source_sha256": digest,
        "bitmask_address": bitmask_address,
        "poll": {
            "address": POLL_ADDRESS,
            "event_class": 2,
            "asserted_transition": 6,
            "cleared_transition": 7,
            "selectors_polled": [0, 1, 2, 3, 4],
        },
        "gpio_table_address": GPIO_TABLE_ADDRESS,
        "gpio_pairs": gpio_pairs,
        "published_properties": published,
        "wrappers": wrappers,
        "conclusion": (
            "MainOutL, MainOutR, Ampout and Headphone are DSP-visible mirrors "
            "of physical jack-detect inputs, not independent output enable/mute controls."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze(args.image.read_bytes())
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
