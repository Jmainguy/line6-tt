#!/usr/bin/env python3
"""Independent serializer for the Windows Interposer message-0x207 envelope."""

from __future__ import annotations

import argparse
import struct

MESSAGE_ID_USB_CONTROL_PACKET = 0x207
HEADER_BYTES = 20
RESPONSE_HEADER_BYTES = 12
WINDOWS_BUFFER_BYTES = 0x54
MAX_PAYLOAD_BYTES = WINDOWS_BUFFER_BYTES - HEADER_BYTES


def setup_packet(
    request_type: int,
    request: int,
    value: int,
    index: int,
    length: int,
) -> bytes:
    return struct.pack("<BBHHH", request_type, request, value, index, length)


def encode_out(setup: bytes, payload: bytes) -> bytes:
    if len(setup) != 8:
        raise ValueError("USB setup packet must contain eight bytes")
    request_type, _, _, _, length = struct.unpack("<BBHHH", setup)
    if request_type & 0x80:
        raise ValueError("OUT envelope requires a host-to-device setup packet")
    if length != len(payload):
        raise ValueError("setup wLength and payload length differ")
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("payload exceeds the Windows 64-byte control-message limit")
    size = HEADER_BYTES + len(payload)
    return struct.pack("<II", size, MESSAGE_ID_USB_CONTROL_PACKET) + bytes(4) + setup + payload


def encode_in_request(setup: bytes) -> bytes:
    if len(setup) != 8:
        raise ValueError("USB setup packet must contain eight bytes")
    request_type, _, _, _, length = struct.unpack("<BBHHH", setup)
    if not request_type & 0x80:
        raise ValueError("IN envelope requires a device-to-host setup packet")
    if length > MAX_PAYLOAD_BYTES:
        raise ValueError("request exceeds the Windows 64-byte control-message limit")
    return struct.pack("<II", HEADER_BYTES, MESSAGE_ID_USB_CONTROL_PACKET) + bytes(4) + setup


def decode_out(envelope: bytes) -> tuple[bytes, bytes]:
    if len(envelope) < HEADER_BYTES:
        raise ValueError("truncated Interposer envelope")
    size, message_id = struct.unpack_from("<II", envelope)
    if size != len(envelope) or message_id != MESSAGE_ID_USB_CONTROL_PACKET:
        raise ValueError("invalid Interposer envelope header")
    setup = envelope[12:20]
    request_type, _, _, _, length = struct.unpack("<BBHHH", setup)
    payload = envelope[20:]
    if request_type & 0x80 or length != len(payload):
        raise ValueError("invalid Interposer OUT transfer")
    return setup, payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--direction", choices=("out", "in"), required=True)
    parser.add_argument("--request", type=lambda value: int(value, 0), required=True)
    parser.add_argument("--payload-hex", default="")
    args = parser.parse_args()
    payload = bytes.fromhex(args.payload_hex)
    request_type = 0x40 if args.direction == "out" else 0xC0
    length = len(payload) if args.direction == "out" else int(args.payload_hex or "0", 0)
    setup = setup_packet(request_type, args.request, 0, 0, length)
    envelope = encode_out(setup, payload) if args.direction == "out" else encode_in_request(setup)
    print(f"setup={setup.hex()}")
    print(f"envelope={envelope.hex()}")
    print(f"envelope_bytes={len(envelope)}")


if __name__ == "__main__":
    main()
