#!/usr/bin/env python3
"""Query a Bluetooth device's SDP server for its Serial Port service.

This is deliberately small and read-only.  It records the raw SDP response and
extracts RFCOMM channel elements from ProtocolDescriptorList structures.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import struct


SDP_PSM = 0x0001
SDP_SERVICE_SEARCH_ATTRIBUTE_REQUEST = 0x06
SDP_SERVICE_SEARCH_ATTRIBUTE_RESPONSE = 0x07


def request(transaction: int, continuation: bytes = b"") -> bytes:
    # ServiceSearchPattern: sequence(UUID16 SerialPort = 0x1101)
    pattern = bytes.fromhex("3503191101")
    # AttributeIDList: sequence(uint32 range 0x0000..0xffff)
    attributes = bytes.fromhex("35050a0000ffff")
    parameters = pattern + b"\xff\xff" + attributes + bytes([len(continuation)]) + continuation
    return struct.pack(">BHH", SDP_SERVICE_SEARCH_ATTRIBUTE_REQUEST, transaction, len(parameters)) + parameters


def query(address: str) -> tuple[bytes, list[str]]:
    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
    sock.settimeout(5.0)
    sock.connect((address, SDP_PSM))
    chunks: list[bytes] = []
    continuation = b""
    transaction = 1
    while True:
        sock.sendall(request(transaction, continuation))
        reply = sock.recv(65535)
        if len(reply) < 8:
            raise ValueError(f"short SDP response: {reply.hex()}")
        pdu, reply_transaction, parameter_length = struct.unpack(">BHH", reply[:5])
        if pdu != SDP_SERVICE_SEARCH_ATTRIBUTE_RESPONSE or reply_transaction != transaction:
            raise ValueError(f"unexpected SDP header: {reply[:5].hex()}")
        parameters = reply[5:5 + parameter_length]
        attribute_bytes = struct.unpack(">H", parameters[:2])[0]
        chunks.append(parameters[2:2 + attribute_bytes])
        tail = parameters[2 + attribute_bytes:]
        if not tail or tail[0] == 0:
            break
        continuation = tail[1:1 + tail[0]]
        transaction = (transaction + 1) & 0xffff
    sock.close()
    blob = b"".join(chunks)

    # RFCOMM descriptor is sequence(UUID16 0x0003, uint8 channel), encoded
    # canonically as 35 05 19 00 03 08 XX. Preserve all matches as evidence.
    channels: list[str] = []
    marker = bytes.fromhex("350519000308")
    start = 0
    while (offset := blob.find(marker, start)) >= 0:
        channels.append(str(blob[offset + len(marker)]))
        start = offset + 1
    return blob, channels


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", default="00:07:80:9E:84:C9")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    blob, channels = query(args.address)
    record = {
        "address": args.address,
        "service_uuid": "0x1101",
        "attribute_bytes": len(blob),
        "rfcomm_channels": channels,
        "attributes_hex": blob.hex(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".bin").write_bytes(blob)
    args.output.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
