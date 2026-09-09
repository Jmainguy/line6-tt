"""Offline model of MainCode 0x10009b0e/0x10009de6; no device I/O."""
from dataclasses import dataclass
import struct


@dataclass(frozen=True)
class Header:
    message_type: int
    flags: int
    payload_length: int
    word1_low: int
    destination: int

    @property
    def padded_length(self) -> int:
        return (self.payload_length + 11) & ~3


def decode_header(data: bytes) -> Header:
    if len(data) != 8:
        raise ValueError("message header must be exactly eight bytes")
    first, second = struct.unpack("<II", data)
    return Header(first >> 28, (first >> 26) & 3, first & 0xffff,
                  second & 0xffff, second >> 16)


def select_route(destination: int, routes: list[tuple[int, int, int]]) -> int | None:
    """Route is (base, ignored-bit mask, target); lowest matching mask wins."""
    if not 0 <= destination <= 0xffff:
        raise ValueError("destination is not a u16")
    selected = None
    best_mask = 0xffffffff
    for base, mask, target in routes:
        if not (0 <= base <= 0xffff and 0 <= mask <= 0xffff):
            raise ValueError("route base/mask is not a u16")
        if destination & ~mask == base and mask < best_mask:
            selected, best_mask = target, mask
    return selected
