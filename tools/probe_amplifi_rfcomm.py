#!/usr/bin/env python3
"""Send one evidence-pinned, non-mutating AMPLIFi RFCOMM request."""

from __future__ import annotations

import argparse
import errno
import json
from pathlib import Path
import select
import socket
import struct
import time

from amplifi_protocol import (
    LinkPacketStream,
    RouterHeader,
    StreamHeader,
    editor_get_version,
    editor_stream_data,
    editor_stream_open,
    link_packet,
    service_stream_control,
)


SOL_BLUETOOTH = 274
BT_SECURITY = 4
BT_SECURITY_LOW = 1


def connect_with_deadline(sock: socket.socket, address: tuple[str, int]) -> None:
    """Use nonblocking RFCOMM so a disturbed adapter cannot hang connect()."""
    sock.setblocking(False)
    result = sock.connect_ex(address)
    if result not in (0, errno.EINPROGRESS, errno.EAGAIN, errno.EWOULDBLOCK):
        raise OSError(result, "RFCOMM connect failed")
    if result:
        _readable, writable, exceptional = select.select([], [sock], [sock], 5.0)
        if not writable or exceptional:
            raise TimeoutError("RFCOMM connect exceeded 5 seconds")
        result = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if result:
            raise OSError(result, "RFCOMM connect failed")
    sock.setblocking(True)


def receive_for(sock: socket.socket, duration: float) -> bytes:
    """Receive for a wall-clock duration, even if the peer retransmits forever."""
    result = bytearray()
    deadline = time.monotonic() + duration
    sock.setblocking(False)
    while (remaining := deadline - time.monotonic()) > 0:
        readable, _, _ = select.select([sock], [], [], remaining)
        if not readable:
            break
        chunk = sock.recv(4096)
        if not chunk:
            break
        result.extend(chunk)
    sock.setblocking(True)
    return bytes(result)


def make_rfcomm_socket() -> socket.socket:
    sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
    sock.setsockopt(SOL_BLUETOOTH, BT_SECURITY, struct.pack("BB", BT_SECURITY_LOW, 0))
    sock.settimeout(5.0)
    return sock


def output_paths(output: Path) -> tuple[Path, Path]:
    """Resolve the transcript paths and refuse evidence replacement."""
    json_path = output.with_suffix(".json")
    bin_path = output.with_suffix(".bin")
    if json_path.exists() or bin_path.exists():
        raise FileExistsError(
            f"refusing to replace probe evidence: {json_path} or {bin_path} exists"
        )
    return json_path, bin_path


def write_connect_failure(
    json_path: Path,
    *,
    address: str,
    channel: int,
    started: float,
    error: BaseException,
) -> None:
    """Persist proof that a failed carrier attempt sent no protocol bytes."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "status": "rfcomm_connect_failed",
        "address": address,
        "channel": channel,
        "connect_elapsed_ms": round((time.monotonic() - started) * 1000, 3),
        "error_type": type(error).__name__,
        "error": str(error),
        "payload_bytes_sent": 0,
        "iap_bytes_sent": 0,
        "framed_bytes_sent": 0,
    }
    json_path.write_text(json.dumps(record, indent=2) + "\n")


def describe_router_payload(payload: bytes) -> dict[str, object] | None:
    """Decode only enough router structure to gate a read-only next step."""
    if len(payload) < 8:
        return None
    try:
        router = RouterHeader.unpack(payload[:8])
    except ValueError:
        return None
    if router.payload_length != len(payload) - 8:
        return None
    result: dict[str, object] = {
        "message_type": router.message_type,
        "protocol": router.protocol,
        "source": router.source,
        "destination": router.destination,
        "body_hex": payload[8:].hex(),
    }
    if router.message_type == 1 and router.payload_length >= 8:
        stream = StreamHeader.unpack(payload[8:16])
        result["stream"] = {
            "flags": stream.flags,
            "sequence": stream.sequence,
            "receive_window": stream.receive_window,
            "data_hex": payload[16:].hex(),
        }
    elif router.message_type == 2 and router.payload_length >= 12:
        stream = StreamHeader.unpack(payload[12:20])
        result["maximum_packet_size"] = struct.unpack_from("<H", payload, 10)[0]
        result["stream"] = {
            "flags": stream.flags,
            "sequence": stream.sequence,
            "receive_window": stream.receive_window,
            "data_hex": payload[20:].hex(),
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", default="00:07:80:9E:84:C9")
    parser.add_argument("--channel", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    json_path, bin_path = output_paths(args.output)

    # Android initializes both robust-channel packet pools to eight entries.
    # Start() copies the receive-pool count to link-header byte 5.
    # AndroidSppMsgChannel's 200 ms state machine emits these plaintext tokens
    # five ticks apart, then waits five more ticks before robust writes are live.
    iap_ok = b"IAP x OK"
    iap_start = b"IAP x START"
    iap_stop = b"IAP x STOP"
    sock = make_rfcomm_socket()
    started = time.monotonic()
    try:
        connect_with_deadline(sock, (args.address, args.channel))
    except BaseException as error:
        sock.close()
        write_connect_failure(
            json_path,
            address=args.address,
            channel=args.channel,
            started=started,
            error=error,
        )
        raise
    connected = time.monotonic()
    sock.sendall(iap_ok)
    startup_sent = time.monotonic()
    # Native Open() runs from a 200 ms periodic timer: OK is queued on its
    # first tick, START five ticks later, and the channel becomes usable only
    # after another five ticks.  Allow the initial tick in addition to both
    # five-tick delays; the previous 1.0 + 1.0 timing sent the stream SYN about
    # one native tick before state 5.
    pre_start = receive_for(sock, 1.25)
    sock.sendall(iap_start)
    post_start = receive_for(sock, 1.25)
    startup_response = pre_start + post_start
    parser_state = LinkPacketStream()
    startup_packets = parser_state.feed(startup_response)
    # Native Start() initializes tx sequence, received-peer sequence, and
    # peer-acknowledged tx sequence to zero. Queueing the first application
    # packet increments tx sequence to one. Header byte 3 is that sender
    # sequence, byte 4 is the last peer sender sequence accepted (not the next
    # expected value), and byte 5 advertises eight free receive packets.
    peer_sequence = startup_packets[-1].header.field3 if startup_packets else 0
    peer_acknowledgement = startup_packets[-1].header.sequence if startup_packets else 0
    local_sequence = 1
    request = link_packet(
        editor_stream_open(), flags=local_sequence, sequence=peer_sequence,
        acknowledgement=8,
    )
    sock.sendall(request)
    sent = time.monotonic()
    response = bytearray()
    deadline = time.monotonic() + 3.0
    sock.setblocking(False)
    acknowledged_peer = peer_sequence
    acknowledgement_packets: list[str] = []
    response_packets = []
    while (remaining := deadline - time.monotonic()) > 0:
        readable, _, _ = select.select([sock], [], [], remaining)
        if not readable:
            break
        chunk = sock.recv(4096)
        if not chunk:
            break
        response.extend(chunk)
        packets = parser_state.feed(chunk)
        response_packets.extend(packets)
        if packets and packets[-1].header.field3 != acknowledged_peer:
            acknowledged_peer = packets[-1].header.field3
            ack = link_packet(
                b"", flags=local_sequence, sequence=acknowledged_peer,
                acknowledgement=8,
            )
            sock.sendall(ack)
            acknowledgement_packets.append(ack.hex())

    router_responses = [
        decoded for packet in response_packets
        if packet.payload and (decoded := describe_router_payload(packet.payload)) is not None
    ]
    reverse_syn = next((item for item in router_responses
        if item["source"] == 0x03EF and item["destination"] == 0x0203
        and item["message_type"] == 2 and item.get("stream", {}).get("flags") & 0x01
    ), None)
    editor_route_accepted = reverse_syn is not None
    stream_ack_request = b""
    stream_ack_response = bytearray()
    stream_ack_packets = []
    if editor_route_accepted:
        # The reverse type-2 SYN is part of a symmetric stream handshake.  A
        # robust-layer ACK does not acknowledge it.  Native flag 0x10 is the
        # reliable-stream ACK; without it the TT retransmits 0x10 controls and
        # does not deliver editor data to the service.
        local_sequence = (local_sequence + 1) & 0xff
        stream_ack_request = link_packet(
            service_stream_control(0x03EF, flags=0x10, stream_sequence=2),
            flags=local_sequence,
            sequence=acknowledged_peer,
            acknowledgement=8,
        )
        sock.setblocking(True)
        sock.sendall(stream_ack_request)
        stream_ack_response.extend(receive_for(sock, 0.5))
        stream_ack_packets = parser_state.feed(stream_ack_response)
        for packet in stream_ack_packets:
            if packet.header.field3 != acknowledged_peer:
                acknowledged_peer = packet.header.field3
                ack = link_packet(
                    b"", flags=local_sequence, sequence=acknowledged_peer,
                    acknowledgement=8,
                )
                sock.sendall(ack)
                acknowledgement_packets.append(ack.hex())
    version_request = b""
    version_sent = time.monotonic()
    version_response = bytearray()
    version_packets = []
    if editor_route_accepted:
        # Only a correlated reply from editor service 0x03ef authorizes the
        # read-only GetVersion. No property or tone write is representable here.
        local_sequence = (local_sequence + 1) & 0xff
        version_request = link_packet(
            editor_stream_data(editor_get_version(), stream_sequence=3),
            flags=local_sequence,
            sequence=acknowledged_peer,
            acknowledgement=8,
        )
        sock.sendall(version_request)
        version_sent = time.monotonic()
        deadline = time.monotonic() + 3.0
        while (remaining := deadline - time.monotonic()) > 0:
            readable, _, _ = select.select([sock], [], [], remaining)
            if not readable:
                break
            chunk = sock.recv(4096)
            if not chunk:
                break
            version_response.extend(chunk)
            packets = parser_state.feed(chunk)
            version_packets.extend(packets)
            if packets and packets[-1].header.field3 != acknowledged_peer:
                acknowledged_peer = packets[-1].header.field3
                ack = link_packet(
                    b"", flags=local_sequence, sequence=acknowledged_peer,
                    acknowledgement=8,
                )
                sock.sendall(ack)
                acknowledgement_packets.append(ack.hex())

    close_request = b""
    close_response = bytearray()
    close_packets = []
    if editor_route_accepted:
        # L6BspMsgPort::close() calls MsgPort_Stream_Close before the Android
        # SPP layer emits STOP.  State 3 becomes state 11, and the deferred
        # sender emits a type-1, header-only stream control with flag 0x02.
        # Sending bare STOP here would reset only the outer robust channel and
        # can leave the TT editor service bound to the abandoned inner stream.
        local_sequence = (local_sequence + 1) & 0xff
        close_request = link_packet(
            service_stream_control(0x03EF, flags=0x12, stream_sequence=4),
            flags=local_sequence,
            sequence=acknowledged_peer,
            acknowledgement=8,
        )
        sock.setblocking(True)
        sock.sendall(close_request)
        close_response.extend(receive_for(sock, 1.0))
        close_packets = parser_state.feed(close_response)
        for packet in close_packets:
            if packet.header.field3 != acknowledged_peer:
                acknowledged_peer = packet.header.field3
                ack = link_packet(
                    b"",
                    flags=local_sequence,
                    sequence=acknowledged_peer,
                    acknowledgement=8,
                )
                sock.sendall(ack)
                acknowledgement_packets.append(ack.hex())

    sock.setblocking(True)
    sock.sendall(iap_stop)
    time.sleep(0.25)
    sock.close()

    json_path.parent.mkdir(parents=True, exist_ok=True)
    bin_path.write_bytes(
        startup_response + response + version_response
    )
    record = {
        "address": args.address,
        "channel": args.channel,
        "iap_ok_hex": iap_ok.hex(),
        "iap_start_hex": iap_start.hex(),
        "iap_stop_hex": iap_stop.hex(),
        "startup_response_hex": startup_response.hex(),
        "startup_response_bytes": len(startup_response),
        "startup_packet_sequences": [packet.header.field3 for packet in startup_packets],
        "startup_peer_sequence": peer_sequence,
        "startup_peer_acknowledgement": peer_acknowledgement,
        "initial_local_sequence": 1,
        "request_hex": request.hex(),
        "request_bytes": len(request),
        "response_hex": bytes(response).hex(),
        "response_bytes": len(response),
        "router_responses": router_responses,
        "editor_route_accepted": editor_route_accepted,
        "reverse_syn": reverse_syn,
        "stream_ack_request_hex": stream_ack_request.hex(),
        "stream_ack_response_hex": bytes(stream_ack_response).hex(),
        "stream_ack_packets": [
            {
                "outer_sequence": packet.header.field3,
                "outer_acknowledgement": packet.header.sequence,
                "payload_hex": packet.payload.hex(),
                "router": describe_router_payload(packet.payload),
            }
            for packet in stream_ack_packets
        ],
        "acknowledgement_packets_hex": acknowledgement_packets,
        "version_request_hex": version_request.hex(),
        "version_response_hex": bytes(version_response).hex(),
        "version_response_bytes": len(version_response),
        "version_packets": [
            {
                "outer_sequence": packet.header.field3,
                "outer_acknowledgement": packet.header.sequence,
                "payload_hex": packet.payload.hex(),
            }
            for packet in version_packets
        ],
        "close_request_hex": close_request.hex(),
        "close_response_hex": bytes(close_response).hex(),
        "close_response_bytes": len(close_response),
        "close_packets": [
            {
                "outer_sequence": packet.header.field3,
                "outer_acknowledgement": packet.header.sequence,
                "payload_hex": packet.payload.hex(),
                "router": describe_router_payload(packet.payload),
            }
            for packet in close_packets
        ],
        "connect_ms": round((connected - started) * 1000, 3),
        "startup_send_ms": round((startup_sent - connected) * 1000, 3),
        "request_send_ms": round((sent - startup_sent) * 1000, 3),
        "version_send_ms": round((version_sent - sent) * 1000, 3),
    }
    json_path.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
