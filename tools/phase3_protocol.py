#!/usr/bin/env python3
"""Host-side reference codec for the stateless TT read-only monitor."""

from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib


MAGIC = b"TTM1"
VERSION = 1
REQUEST = 0x69
REQUEST_TYPE_IN = 0xC0
REQUEST_TYPE_OUT = 0x40
MAX_PACKET = 64


@dataclass(frozen=True)
class Response:
    command: int
    status: int
    flags: int
    sequence: int
    body: bytes


def setup_packet(command: int, sequence: int = 0, length: int = MAX_PACKET,
                 request_type: int = REQUEST_TYPE_IN) -> bytes:
    if not 0 <= command <= 0xFFFF:
        raise ValueError("command is outside u16")
    if not 0 <= sequence <= 0xFFFF:
        raise ValueError("sequence is outside u16")
    if not 0 <= length <= MAX_PACKET:
        raise ValueError("EP0 length is outside 0..64")
    return struct.pack("<BBHHH", request_type, REQUEST, command, sequence, length)


def decode_response(packet: bytes) -> Response:
    if not 16 <= len(packet) <= MAX_PACKET:
        raise ValueError("monitor response length is outside 16..64")
    if packet[:4] != MAGIC:
        raise ValueError("monitor response magic mismatch")
    version, command, status, flags, sequence, body_length = struct.unpack_from(
        "<BBBBHH", packet, 4
    )
    if version != VERSION:
        raise ValueError("unsupported monitor protocol version")
    expected = 12 + body_length + 4
    if expected != len(packet):
        raise ValueError("monitor body length does not match packet")
    stored_crc = struct.unpack_from("<I", packet, len(packet) - 4)[0]
    calculated_crc = zlib.crc32(packet[:-4]) & 0xFFFFFFFF
    if stored_crc != calculated_crc:
        raise ValueError("monitor response CRC mismatch")
    return Response(command, status, flags, sequence, packet[12:-4])
