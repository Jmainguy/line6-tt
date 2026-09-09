#!/usr/bin/env python3
"""Validate and refresh integrity fields in AMPLIFi ARM firmware images."""

from __future__ import annotations

import struct
import zlib


MAGIC = 0x230B0C5E
HEADER_SIZE = 0x34


def validate_image(data: bytes) -> None:
    if len(data) < HEADER_SIZE:
        raise ValueError("firmware image is shorter than its header")
    magic, primary_end, primary_crc = struct.unpack_from("<III", data)
    if magic != MAGIC:
        raise ValueError("not an AMPLIFi ARM firmware image")
    if not HEADER_SIZE <= primary_end <= len(data):
        raise ValueError("invalid primary image boundary")
    calculated = zlib.crc32(data[HEADER_SIZE:primary_end]) & 0xFFFFFFFF
    if calculated != primary_crc:
        raise ValueError(
            f"primary CRC mismatch: stored=0x{primary_crc:08x}, calculated=0x{calculated:08x}"
        )
    secondary_crc = struct.unpack_from("<I", data, 0x24)[0]
    if primary_end < len(data):
        calculated = zlib.crc32(data[primary_end:]) & 0xFFFFFFFF
        if calculated != secondary_crc:
            raise ValueError(
                f"secondary CRC mismatch: stored=0x{secondary_crc:08x}, "
                f"calculated=0x{calculated:08x}"
            )


def refresh_checksums(data: bytes) -> bytes:
    """Refresh both same-size image CRCs while preserving all other bytes."""
    if len(data) < HEADER_SIZE or struct.unpack_from("<I", data)[0] != MAGIC:
        raise ValueError("not an AMPLIFi ARM firmware image")
    primary_end = struct.unpack_from("<I", data, 4)[0]
    if not HEADER_SIZE <= primary_end <= len(data):
        raise ValueError("invalid primary image boundary")
    result = bytearray(data)
    struct.pack_into("<I", result, 8, zlib.crc32(result[HEADER_SIZE:primary_end]) & 0xFFFFFFFF)
    if primary_end < len(result):
        struct.pack_into("<I", result, 0x24, zlib.crc32(result[primary_end:]) & 0xFFFFFFFF)
    validate_image(bytes(result))
    return bytes(result)
