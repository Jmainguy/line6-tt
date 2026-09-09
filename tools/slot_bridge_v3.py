#!/usr/bin/env python3
"""Offline wire codec and reference state machine for the TT slot bridge v3."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct
import zlib

from amplifi_firmware import validate_image


MAGIC = 0x33425454
VERSION = 3
HEADER = struct.Struct("<IHHIII")
MAX_TRANSFER = 64
MAX_BODY = MAX_TRANSFER - HEADER.size


class ProtocolError(ValueError):
    pass


def validate_main_slot_envelope(
    envelope: bytes, required_version: int = 0x02610000
) -> bytes:
    """Validate a complete used-length slot-0 envelope and return its payload."""
    if not 0x200 <= len(envelope) <= 0x400000:
        raise ProtocolError("slot-0 envelope length is invalid")
    magic, version, stored_crc, size = struct.unpack_from("<4I", envelope)
    if magic != 0x56112603 or version != required_version:
        raise ProtocolError("outer slot magic/version mismatch")
    if envelope[0x10:0x200] != bytes(0x1F0):
        raise ProtocolError("outer slot reserved bytes are not zero")
    if size != len(envelope) - 0x200:
        raise ProtocolError("outer slot payload length mismatch")
    payload = envelope[0x200:]
    if zlib.crc32(payload) & 0xFFFFFFFF != stored_crc:
        raise ProtocolError("outer slot payload CRC mismatch")
    try:
        validate_image(payload)
    except ValueError as error:
        raise ProtocolError(f"inner MainCode image is invalid: {error}") from error
    if struct.unpack_from("<I", payload, 0x18)[0] != 0x10000000:
        raise ProtocolError("MainCode primary base mismatch")
    if struct.unpack_from("<I", payload, 0x2C)[0] != 0x14010000:
        raise ProtocolError("MainCode SPIFI base mismatch")
    return payload


@dataclass(frozen=True)
class Frame:
    command: int
    sequence: int
    body: bytes = b""

    def encode(self) -> bytes:
        if not 0 <= self.command <= 0xFFFF:
            raise ProtocolError("command is outside u16")
        if not 0 <= self.sequence <= 0xFFFFFFFF:
            raise ProtocolError("sequence is outside u32")
        if len(self.body) > MAX_BODY:
            raise ProtocolError("frame exceeds one 64-byte EP0 transfer")
        zero_header = HEADER.pack(
            MAGIC, VERSION, self.command, self.sequence, len(self.body), 0
        )
        crc = zlib.crc32(zero_header + self.body) & 0xFFFFFFFF
        return HEADER.pack(
            MAGIC, VERSION, self.command, self.sequence, len(self.body), crc
        ) + self.body

    @classmethod
    def decode(cls, wire: bytes) -> "Frame":
        if not HEADER.size <= len(wire) <= MAX_TRANSFER:
            raise ProtocolError("wire length is outside one EP0 transfer")
        magic, version, command, sequence, size, stored_crc = HEADER.unpack_from(wire)
        if magic != MAGIC or version != VERSION:
            raise ProtocolError("bridge magic/version mismatch")
        if size != len(wire) - HEADER.size:
            raise ProtocolError("body length mismatch")
        body = wire[HEADER.size:]
        zero_header = HEADER.pack(magic, version, command, sequence, size, 0)
        if zlib.crc32(zero_header + body) & 0xFFFFFFFF != stored_crc:
            raise ProtocolError("frame CRC mismatch")
        return cls(command, sequence, body)


class ReferenceStage:
    """Host-testable model of the firmware's fail-closed staging transaction."""

    def __init__(self, current: bytes):
        self.current = current
        self.expected_current: bytes | None = None
        self.expected_new: bytes | None = None
        self.expected_length = 0
        self.staged = bytearray()
        self.verified = False
        self.challenge: bytes | None = None

    def begin(self, expected_current: bytes, new_length: int) -> None:
        if hashlib.sha256(self.current).digest() != expected_current:
            raise ProtocolError("active slot source hash mismatch")
        if not 1 <= new_length <= 0x400000:
            raise ProtocolError("staged slot envelope length is invalid")
        self.expected_current = expected_current
        self.expected_length = new_length
        self.expected_new = None
        self.staged.clear()
        self.verified = False
        self.challenge = None

    def set_expected_hash(self, expected_new: bytes) -> None:
        if self.expected_current is None or len(expected_new) != 32:
            raise ProtocolError("stage has not begun or SHA-256 has wrong length")
        self.expected_new = expected_new

    def write(self, offset: int, data: bytes) -> None:
        if self.expected_new is None:
            raise ProtocolError("new image hash is not bound")
        if offset != len(self.staged):
            raise ProtocolError("stage writes must be sequential")
        if not data or len(data) > 40:
            raise ProtocolError("stage chunk is empty or exceeds the wire bound")
        if len(self.staged) + len(data) > self.expected_length:
            raise ProtocolError("stage exceeds declared length")
        self.staged.extend(data)
        self.verified = False
        self.challenge = None

    def verify(self) -> bytes:
        if len(self.staged) != self.expected_length:
            raise ProtocolError("stage is incomplete")
        actual = hashlib.sha256(self.staged).digest()
        if actual != self.expected_new:
            raise ProtocolError("staged SHA-256 mismatch")
        self.verified = True
        return actual

    def issue_challenge(self, nonce: bytes) -> bytes:
        if not self.verified or len(nonce) != 16:
            raise ProtocolError("verified stage and 16-byte nonce are required")
        self.challenge = hashlib.sha256(
            b"TTB3-COMMIT"
            + nonce
            + self.expected_current
            + self.expected_new
            + self.expected_length.to_bytes(4, "little")
        ).digest()
        return self.challenge

    def commit(self, challenge: bytes) -> bytes:
        if not self.verified or self.challenge is None or challenge != self.challenge:
            raise ProtocolError("commit challenge mismatch")
        self.current = bytes(self.staged)
        if hashlib.sha256(self.current).digest() != self.expected_new:
            raise ProtocolError("post-commit physical reread hash mismatch")
        self.abort()
        return self.current

    def abort(self) -> None:
        self.expected_current = None
        self.expected_new = None
        self.expected_length = 0
        self.staged.clear()
        self.verified = False
        self.challenge = None
