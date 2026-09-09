#!/usr/bin/env python3
"""Close one abandoned AMPLIFi editor stream without sending editor commands."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import struct
import time

from amplifi_protocol import LinkPacketStream, link_packet, service_stream_control
from probe_amplifi_rfcomm import (
    BT_SECURITY,
    BT_SECURITY_LOW,
    SOL_BLUETOOTH,
    connect_with_deadline,
    describe_router_payload,
    receive_for,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", default="00:07:80:9E:84:C9")
    parser.add_argument("--channel", type=int, default=1)
    parser.add_argument("--stream-sequence", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    sock.setsockopt(SOL_BLUETOOTH, BT_SECURITY, struct.pack("BB", BT_SECURITY_LOW, 0))
    sock.settimeout(5.0)
    connect_with_deadline(sock, (args.address, args.channel))
    sock.sendall(b"IAP x OK")
    before_start = receive_for(sock, 1.25)
    sock.sendall(b"IAP x START")
    after_start = receive_for(sock, 1.25)

    stream = LinkPacketStream()
    startup_packets = stream.feed(before_start + after_start)
    peer_sequence = startup_packets[-1].header.field3 if startup_packets else 0
    if not 0 <= args.stream_sequence <= 0xff:
        raise ValueError("stream sequence must fit in one byte")
    # ACK|FIN is required when the peer has outstanding ACK controls. No editor
    # command, property payload, or arbitrary destination is representable.
    close = link_packet(
        service_stream_control(
            0x03EF, flags=0x12, stream_sequence=args.stream_sequence
        ),
        flags=1,
        sequence=peer_sequence,
        acknowledgement=8,
    )
    sock.sendall(close)
    response = receive_for(sock, 1.0)
    response_packets = stream.feed(response)
    acknowledgements: list[str] = []
    acknowledged_peer = peer_sequence
    for packet in response_packets:
        if packet.header.field3 != acknowledged_peer:
            acknowledged_peer = packet.header.field3
            ack = link_packet(
                b"", flags=1, sequence=acknowledged_peer, acknowledgement=8
            )
            sock.sendall(ack)
            acknowledgements.append(ack.hex())
    sock.sendall(b"IAP x STOP")
    time.sleep(0.25)
    sock.close()

    record = {
        "address": args.address,
        "operation": "fixed editor reliable-stream close only",
        "stream_sequence": args.stream_sequence,
        "stream_flags": 0x12,
        "editor_commands_sent": 0,
        "startup_hex": (before_start + after_start).hex(),
        "startup_packets": len(startup_packets),
        "peer_sequence": peer_sequence,
        "close_hex": close.hex(),
        "response_hex": response.hex(),
        "response_packets": [
            {
                "outer_sequence": p.header.field3,
                "outer_acknowledgement": p.header.sequence,
                "payload_hex": p.payload.hex(),
                "router": describe_router_payload(p.payload),
            }
            for p in response_packets
        ],
        "acknowledgements_hex": acknowledgements,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
