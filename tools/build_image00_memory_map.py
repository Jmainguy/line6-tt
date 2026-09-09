#!/usr/bin/env python3
"""Build an element-aware sparse runtime map for an AMPLIFi ARM image."""

from __future__ import annotations

import argparse
from pathlib import Path
import struct

from amplifi_firmware import validate_image
from amplifi_loader_elements import parse_primary_elements


HEADER_BYTES = 0x34


def build(decoded: bytes) -> tuple[bytes, dict[str, object]]:
    validate_image(decoded)
    primary_end = struct.unpack_from("<I", decoded, 4)[0]
    secondary_base = struct.unpack_from("<I", decoded, 0x2C)[0]
    elements = parse_primary_elements(decoded)
    secondary = decoded[primary_end:]
    mapped_elements = [element for element in elements if element.destination < secondary_base]
    if not mapped_elements:
        raise ValueError("no load elements fit below the secondary mapping")
    image_base = min(element.destination for element in mapped_elements)
    image_end = secondary_base + len(secondary)
    mapped = bytearray(image_end - image_base)
    ranges: list[dict[str, int]] = []
    for element in mapped_elements:
        data = decoded[element.data_offset:element.data_end]
        offset = element.destination - image_base
        mapped[offset:offset + len(data)] = data
        ranges.append({
            "descriptor_offset": element.descriptor_offset,
            "file_start": element.data_offset,
            "file_end": element.data_end,
            "runtime_start": element.destination,
            "runtime_end": element.runtime_end,
        })
    mapped[secondary_base - image_base:] = secondary
    return bytes(mapped), {
        "image_base": image_base,
        "load_elements": ranges,
        "secondary_file_start": primary_end,
        "secondary_file_end": len(decoded),
        "secondary_runtime_start": secondary_base,
        "secondary_runtime_end": secondary_base + len(secondary),
        "excluded_high_elements": [
            {
                "descriptor_offset": element.descriptor_offset,
                "runtime_start": element.destination,
                "runtime_end": element.runtime_end,
            }
            for element in elements if element.destination >= secondary_base
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    mapped, layout = build(args.decoded.read_bytes())
    args.output.write_bytes(mapped)
    print(f"image_base=0x{layout['image_base']:x}")
    for index, element in enumerate(layout["load_elements"]):
        print(f"element_{index}=0x{element['runtime_start']:x}..0x{element['runtime_end']:x}")
    print(f"secondary=0x{layout['secondary_runtime_start']:x}..0x{layout['secondary_runtime_end']:x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
