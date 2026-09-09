#!/usr/bin/env python3
"""Build the exact bounded No-Amp proxy frame from the pinned numeric bundle."""
import argparse
import hashlib
import struct
from pathlib import Path

IMAGE_SHA = "af1d19338c4e25ba2df7d3336b70eb354c889865329c10dba1816f20401008ef"
PAYLOAD_SHA = "c79555eaee38207efec153f93e39afa6d2e54b8dd518eee58e7073e9871202a6"
PAYLOAD_OFFSET = 0xA6850
PAYLOAD_LENGTH = 396
FRAME_LENGTH = 408


def build(image: bytes, request_id: int, object_handle: int) -> bytes:
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA:
        raise ValueError("numeric bundle hash mismatch")
    if not 0x80000000 <= request_id < 0xFFFFFFFF:
        raise ValueError("request ID is outside the diagnostic partition")
    if not object_handle or object_handle == 0xFFFFFFFF:
        raise ValueError("invalid DSP object handle")
    payload = image[PAYLOAD_OFFSET:PAYLOAD_OFFSET + PAYLOAD_LENGTH]
    if len(payload) != PAYLOAD_LENGTH or hashlib.sha256(payload).hexdigest() != PAYLOAD_SHA:
        raise ValueError("No-Amp payload mismatch")
    frame = struct.pack("<III", 0x03000064, request_id, object_handle) + payload
    if len(frame) != FRAME_LENGTH:
        raise AssertionError("model frame length changed")
    return frame


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--request-id", type=lambda x: int(x, 0), required=True)
    parser.add_argument("--object-handle", type=lambda x: int(x, 0), required=True)
    args = parser.parse_args()
    frame = build(args.image.read_bytes(), args.request_id, args.object_handle)
    args.output.write_bytes(frame)
    print(f"{hashlib.sha256(frame).hexdigest()}  {args.output}")


if __name__ == "__main__":
    main()
