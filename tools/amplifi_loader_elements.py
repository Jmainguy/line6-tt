#!/usr/bin/env python3
"""Parse the element chain inside an AMPLIFi ARM image's primary object."""

from __future__ import annotations

from dataclasses import dataclass
import struct

from amplifi_firmware import validate_image


HEADER_SIZE = 0x34
DESCRIPTOR_SIZE = 12


@dataclass(frozen=True)
class LoadElement:
    descriptor_offset: int
    length: int
    destination: int
    next_offset: int

    @property
    def data_offset(self) -> int:
        return self.descriptor_offset + DESCRIPTOR_SIZE

    @property
    def data_end(self) -> int:
        return self.data_offset + self.length

    @property
    def runtime_end(self) -> int:
        return self.destination + self.length

    def file_offset_for_runtime(self, address: int) -> int:
        if not self.destination <= address < self.runtime_end:
            raise ValueError(f"0x{address:08x} is outside this load element")
        return self.data_offset + address - self.destination


def parse_primary_elements(image: bytes) -> list[LoadElement]:
    validate_image(image)
    primary_end = struct.unpack_from("<I", image, 4)[0]
    count = struct.unpack_from("<I", image, 0x10)[0]
    if not 1 <= count <= 32:
        raise ValueError(f"implausible load-element count {count}")
    result: list[LoadElement] = []
    offset = HEADER_SIZE
    for index in range(count):
        if offset + DESCRIPTOR_SIZE > primary_end:
            raise ValueError(f"load-element {index} descriptor exceeds primary object")
        length, destination, next_offset = struct.unpack_from("<III", image, offset)
        element = LoadElement(offset, length, destination, next_offset)
        if length == 0 or element.data_end > primary_end:
            raise ValueError(f"load-element {index} data exceeds primary object")
        if element.data_end != next_offset:
            raise ValueError(
                f"load-element {index} is not contiguous: data_end=0x{element.data_end:x} "
                f"next=0x{next_offset:x}"
            )
        result.append(element)
        offset = next_offset
    if result[-1].data_end not in (primary_end, primary_end - 1):
        raise ValueError("load-element chain does not terminate at the primary boundary")
    return result
