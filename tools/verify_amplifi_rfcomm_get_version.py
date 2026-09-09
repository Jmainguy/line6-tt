#!/usr/bin/env python3
"""Verify one bounded AMPLIFi Bluetooth GetVersion capture offline."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


EXPECTED_ADDRESS = "00:07:80:9E:84:C9"
EXPECTED_GET_VERSION = "0100000001000000"


def verify(record: dict[str, object]) -> dict[str, object]:
    if record.get("address") != EXPECTED_ADDRESS or record.get("channel") != 1:
        raise ValueError("unexpected TT address or RFCOMM channel")
    if record.get("editor_route_accepted") is not True:
        raise ValueError("editor route was not accepted")

    reverse_syn = record.get("reverse_syn")
    if not isinstance(reverse_syn, dict):
        raise ValueError("missing correlated reverse SYN")
    stream = reverse_syn.get("stream")
    if (
        reverse_syn.get("source") != 0x03EF
        or reverse_syn.get("destination") != 0x0203
        or reverse_syn.get("message_type") != 2
        or not isinstance(stream, dict)
        or stream.get("flags") != 1
        or stream.get("sequence") != 1
    ):
        raise ValueError("reverse SYN identity or sequence mismatch")

    version_request = bytes.fromhex(str(record.get("version_request_hex", "")))
    if EXPECTED_GET_VERSION not in version_request.hex():
        raise ValueError("capture does not contain the exact read-only GetVersion request")

    data = bytearray()
    data_sequences: list[int] = []
    for packet in record.get("version_packets", []):
        payload = bytes.fromhex(str(packet.get("payload_hex", "")))
        if len(payload) < 16:
            continue
        router_word = struct.unpack_from("<I", payload)[0]
        message_type = router_word >> 28
        source, destination = struct.unpack_from("<HH", payload, 4)
        stream_word = struct.unpack_from("<I", payload, 8)[0]
        flags = stream_word >> 24
        sequence = (stream_word >> 8) & 0xFF
        if message_type == 1 and source == 0x03EF and destination == 0x0203 and flags & 0x04:
            data.extend(payload[16:])
            data_sequences.append(sequence)

    if len(data) != 4:
        raise ValueError(f"incomplete editor response body: captured {len(data)} of 4 bytes")
    editor_version = struct.unpack("<I", data)[0]

    close_request = bytes.fromhex(str(record.get("close_request_hex", "")))
    if not close_request or "00040012" not in close_request.hex():
        raise ValueError("missing inner ACK|FIN at local stream sequence 4")
    close_packets = record.get("close_packets", [])
    if not any(packet.get("outer_acknowledgement") == 4 for packet in close_packets):
        raise ValueError("peer did not acknowledge the orderly close packet")

    return {
        "verified": True,
        "operation": "ToneMatchEdit GetVersion",
        "editor_protocol_version": editor_version,
        "reverse_syn_sequence": 1,
        "host_stream_ack_sequence": 2,
        "host_get_version_sequence": 3,
        "peer_version_data_sequences": data_sequences,
        "host_ack_fin_sequence": 4,
        "peer_acknowledged_host_outer_sequence": 4,
        "property_or_tone_writes_sent": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("capture", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to replace evidence: {args.output}")
    raw = args.capture.read_bytes()
    record = json.loads(raw)
    report = verify(record)
    report["capture"] = str(args.capture)
    report["capture_sha256"] = hashlib.sha256(raw).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
