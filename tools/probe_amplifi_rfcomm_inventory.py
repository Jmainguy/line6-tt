#!/usr/bin/env python3
"""Acquire a bounded, read-only ToneMatch editor inventory over Bluetooth."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import select
import socket
import struct
import time
import zlib

from amplifi_protocol import (
    EditorCommand,
    LinkPacketStream,
    RouterHeader,
    StreamHeader,
    editor_get_addressable_slots,
    editor_get_dsp_model_param,
    editor_get_num_addressable_slots,
    editor_get_symbol_table,
    editor_get_symbol_table_size,
    editor_get_version,
    editor_query_current_dsp_model,
    link_packet,
    service_stream_open,
    service_stream_control,
    service_stream_data,
)
from probe_amplifi_rfcomm import (
    connect_with_deadline,
    make_rfcomm_socket,
    output_paths,
    receive_for,
    write_connect_failure,
)


ADDRESS = "00:07:80:9E:84:C9"
CHANNEL = 1
# L6AndroidNdkDevice::connectWithObjHelper constructs kEditorMode (enum 2)
# with remote endpoint 0x03ed and local port/node identity 0x0202.  Enum 3 is
# the distinct librarian at 0x03ef/0x0203; using it was the source of the
# observed preset-count response (100) to command 5.
EDITOR_REMOTE = 0x03ED
EDITOR_LOCAL = 0x0202
EDITOR_LOCAL_ID = 2
SYMBOL_SIZE = 23_493
MAX_SYMBOL_TABLE_SIZE = 65_536
# Admit the complete bounded symbol-table response.  The endpoint uses this as
# a cumulative receive endpoint; the client advances it as bytes are consumed.
RECEIVE_CREDIT = MAX_SYMBOL_TABLE_SIZE + 8
SYMBOL_SHA256 = "505d744d635eff2edc5a0c2b23afe6ec23491a6cf1c8998d0104921d8db2c33c"
SYMBOL_CRC32 = 0x2D4D4312
MAX_SLOTS = 1_024
TT_261_WIRE_VERSION = 0x02610000
READ_ONLY_REQUEST_LENGTHS = {1: 0, 2: 0, 3: 0, 4: 4, 5: 0, 6: 0, 7: 4, 9: 8}
GUITAR_FLOW_SLOT = 0x254
GUITAR_FLOW_PROPERTIES = (
    (0x214, "FX3Mix"), (0x237, "VolumePost"), (0x21C, "ChannelVolume"),
    (0x212, "FX2Mix"), (0x210, "FX1Mix"), (0x216, "FX4Mix"),
    (0x238, "FX1Post"), (0x239, "FX2Post"), (0x23A, "FX3Post"),
    (0x23B, "FX4Post"), (0x23C, "WahEnable"), (0x23D, "FX4Enable"),
    (0x23E, "FX3Enable"), (0x23F, "FX2Enable"), (0x240, "FX1Enable"),
    (0x241, "VolumePedalEnable"), (0x242, "PostCompEnable"),
    (0x243, "PostEQEnable"), (0x244, "headphone"), (0x245, "GateEnable"),
    (0x246, "CabEnable"), (0x247, "StudioMode"), (0x248, "FX1MixType"),
    (0x249, "FX2MixType"), (0x24A, "FX3MixType"),
)


def validate_read_only_request(request: bytes) -> int:
    command = EditorCommand.unpack(request)
    expected = READ_ONLY_REQUEST_LENGTHS.get(command.command_id)
    if expected is None:
        raise ValueError(f"editor command {command.command_id} is not in the read-only allowlist")
    if len(command.body) != expected:
        raise ValueError(
            f"editor command {command.command_id} body is {len(command.body)} bytes, expected {expected}"
        )
    return command.command_id


def parse_editor_wire_response(wire: bytes, expected_body: int, label: str) -> bytes:
    if len(wire) != 8 + expected_body:
        raise ValueError(f"{label} response is {len(wire)} bytes, expected {8 + expected_body}")
    message_type, body_length = struct.unpack_from("<II", wire)
    if message_type != 1 or body_length != expected_body:
        raise ValueError(
            f"{label} envelope is type {message_type}, body {body_length}; "
            f"expected type 1, body {expected_body}"
        )
    return wire[8:]


def parse_typed_parameter(body: bytes) -> dict[str, object]:
    if len(body) != 12:
        raise ValueError("typed parameter response must be exactly 12 bytes")
    result, wire_tag, value_bits = struct.unpack("<iII", body)
    if result != 0:
        raise ValueError(f"typed parameter read failed with result {result}")
    # FirmwareServiceInterfaceEditor's exact conversion routines at x86
    # libAmplifiRemoteNdk.so 0x000dc3d0/0x000dc4c5 establish the editor-wire
    # ABI independently of the symbol catalog's descriptor classes:
    #   wire 2 <-> integer/symbol scalar, wire 3 <-> bool, wire 4 <-> float.
    # Tag 1 converts to a separate L6Variant class whose semantics are not yet
    # needed here.  Preserve every bounded unknown record losslessly rather
    # than inventing an interpretation or aborting a read-only inventory.
    decoded: object | None = None
    interpretation = "unresolved"
    if wire_tag == 4:
        decoded = struct.unpack("<f", struct.pack("<I", value_bits))[0]
        interpretation = "float32"
    elif wire_tag == 3:
        decoded = bool(value_bits)
        interpretation = "boolean"
    elif wire_tag == 2:
        decoded = value_bits
        interpretation = "integer_or_symbol"
    return {
        "wire_tag": wire_tag,
        "value_bits": f"0x{value_bits:08x}",
        "interpretation": interpretation,
        "value": decoded,
    }


def parse_symbols(data: bytes) -> list[str]:
    if len(data) < 8:
        raise ValueError("symbol table is shorter than its header")
    count, declared_size = struct.unpack_from("<II", data)
    if declared_size != len(data) or count > 4_096:
        raise ValueError("symbol table size/count is outside the pinned envelope")
    pool = 8 + count * 12
    if pool > len(data):
        raise ValueError("symbol entries exceed the table")
    names: list[str] = []
    for symbol_id in range(count):
        offset, expected_crc, length = struct.unpack_from("<III", data, 8 + symbol_id * 12)
        start = pool + offset
        end = start + length
        if end >= len(data) or data[end] != 0:
            raise ValueError(f"symbol {symbol_id} has invalid bounds")
        raw = data[start:end]
        if zlib.crc32(raw) & 0xFFFFFFFF != expected_crc:
            raise ValueError(f"symbol {symbol_id} has invalid CRC32")
        names.append(raw.decode("utf-8"))
    return names


class ReadOnlyEditorSession:
    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.parser = LinkPacketStream()
        self.local_outer = 0
        self.peer_outer = 0
        self.peer_acknowledged_local_outer = 0
        # RobustSerialMsgChannel_Start initializes its cumulative released-RX
        # packet counter (+0x59) to the input-packet pool size.  Native
        # CompleteInPacket increments it once whenever the consumer releases a
        # packet.  Wire byte 5 carries that counter; keeping it fixed exhausts
        # the peer's initial transmit allowance after one short burst.
        self.advertised_outer_credit = 8
        self.local_stream = 1
        # The reverse SYN negotiates the initial receive window.  MsgPort then
        # advertises a cumulative endpoint as bytes leave its circular buffer.
        self.advertised_receive_window = RECEIVE_CREDIT
        self.seen_router_payloads: set[bytes] = set()
        self.transcript: list[dict[str, object]] = []

    def _send_payload(self, payload: bytes, kind: str) -> None:
        self.local_outer = (self.local_outer + 1) & 0xFF
        wire = link_packet(
            payload,
            flags=self.local_outer,
            sequence=self.peer_outer,
            acknowledgement=self.advertised_outer_credit,
        )
        self.sock.sendall(wire)
        self.transcript.append({"direction": "host", "kind": kind, "wire_hex": wire.hex()})

    def _send_outer_ack(self) -> None:
        wire = link_packet(
            b"",
            flags=self.local_outer,
            sequence=self.peer_outer,
            acknowledgement=self.advertised_outer_credit,
        )
        self.sock.sendall(wire)

    def _complete_outer_packet(self) -> None:
        """Release one accepted robust packet and advertise its replacement."""
        self.advertised_outer_credit = (self.advertised_outer_credit + 1) & 0xFF

    def _accept_outer_sequence(self, sequence: int) -> bool:
        """Accept only the next cumulative robust sequence, never ACK a gap."""
        if (sequence - self.peer_outer) & 0xFF != 1:
            return False
        self.peer_outer = sequence
        self._complete_outer_packet()
        return True

    def _ack_consumed_data(self, size: int) -> None:
        if size <= 0:
            raise ValueError("consumed stream data must be nonempty")
        self.advertised_receive_window = (
            self.advertised_receive_window + size
        ) & 0xFFFFFFFF
        self.local_stream = (self.local_stream + 1) & 0xFF
        self._send_payload(
            service_stream_control(
                EDITOR_REMOTE,
                flags=0x10,
                stream_sequence=self.local_stream,
                receive_window=self.advertised_receive_window,
                local_id=EDITOR_LOCAL_ID,
            ),
            "stream_ack_window",
        )

    @staticmethod
    def _router(payload: bytes) -> tuple[RouterHeader, StreamHeader, bytes] | None:
        if len(payload) < 16:
            return None
        router = RouterHeader.unpack(payload[:8])
        if router.payload_length != len(payload) - 8:
            return None
        if router.message_type == 1:
            stream = StreamHeader.unpack(payload[8:16])
            return router, stream, payload[16:]
        if router.message_type == 2 and len(payload) >= 20:
            stream = StreamHeader.unpack(payload[12:20])
            return router, stream, payload[20:]
        return None

    def _receive(self, duration: float) -> list[bytes]:
        data_fragments: list[bytes] = []
        deadline = time.monotonic() + duration
        self.sock.setblocking(False)
        while (remaining := deadline - time.monotonic()) > 0:
            readable, _, _ = select.select([self.sock], [], [], remaining)
            if not readable:
                break
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            for packet in self.parser.feed(chunk):
                self.peer_acknowledged_local_outer = packet.header.sequence
                accepted = self._accept_outer_sequence(packet.header.field3)
                if packet.header.field3 != self.peer_outer or accepted:
                    self._send_outer_ack()
                if not accepted:
                    continue
                decoded = self._router(packet.payload)
                if decoded is None or packet.payload in self.seen_router_payloads:
                    continue
                self.seen_router_payloads.add(packet.payload)
                router, stream, data = decoded
                self.transcript.append({
                    "direction": "peer",
                    "outer_sequence": packet.header.field3,
                    "outer_acknowledgement": packet.header.sequence,
                    "source": router.source,
                    "destination": router.destination,
                    "stream_sequence": stream.sequence,
                    "stream_flags": stream.flags,
                    "data_bytes": len(data),
                    "data_sha256": hashlib.sha256(data).hexdigest() if data else None,
                    "data_hex": data.hex() if len(data) <= 256 else None,
                })
                if (
                    router.source == EDITOR_REMOTE
                    and router.destination == EDITOR_LOCAL
                    and router.message_type == 1
                    and stream.flags & 0x04
                ):
                    data_fragments.append(data)
                    # Releasing the robust packet and releasing its bytes from
                    # MsgPort's circular stream buffer are distinct native
                    # completion operations.  Advertise both cumulative
                    # credits, even though the admitted window covers the
                    # bounded response, so the peer can flush its final short
                    # fragment.
                    self._ack_consumed_data(len(data))
        self.sock.setblocking(True)
        return data_fragments

    def open(self) -> None:
        self._send_payload(
            service_stream_open(EDITOR_REMOTE, local_id=EDITOR_LOCAL_ID),
            "stream_syn",
        )
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            self._receive(min(0.5, deadline - time.monotonic()))
            for item in self.transcript:
                if (
                    item.get("direction") == "peer"
                    and item.get("source") == EDITOR_REMOTE
                    and item.get("destination") == EDITOR_LOCAL
                    and item.get("stream_flags") == 1
                    and item.get("stream_sequence") == 1
                ):
                    self.local_stream = 2
                    self._send_payload(
                        service_stream_control(
                            EDITOR_REMOTE,
                            flags=0x10,
                            stream_sequence=2,
                            receive_window=self.advertised_receive_window,
                            local_id=EDITOR_LOCAL_ID,
                        ),
                        "stream_syn_ack",
                    )
                    self._receive(0.35)
                    return
        raise TimeoutError("no correlated reverse editor SYN")

    def transaction(self, request: bytes, expected: int, label: str) -> bytes:
        command_id = validate_read_only_request(request)
        return self._transaction_validated(request, expected, label, command_id)

    def transaction_set_parameter(self, request: bytes, label: str) -> bytes:
        """Transmit only one structurally exact stock editor command-10 setter."""
        command = EditorCommand.unpack(request)
        if command.command_id != 10 or len(command.body) != 16:
            raise ValueError("setter must be editor command 10 with exactly 16 body bytes")
        return self._transaction_validated(request, 4, label, command.command_id)

    def _transaction_validated(
        self, request: bytes, expected: int, label: str, command_id: int
    ) -> bytes:
        if expected < 0 or expected > MAX_SYMBOL_TABLE_SIZE:
            raise ValueError("response bound exceeds the read-only inventory envelope")
        self.local_stream = (self.local_stream + 1) & 0xFF
        self._send_payload(
            service_stream_data(
                EDITOR_REMOTE,
                request,
                stream_sequence=self.local_stream,
                receive_window=self.advertised_receive_window,
                local_id=EDITOR_LOCAL_ID,
                flush=True,
            ),
            label,
        )
        result = bytearray()
        wire_expected = 8 + expected
        deadline = time.monotonic() + (30.0 if expected > 4_096 else 8.0)
        while len(result) < wire_expected and time.monotonic() < deadline:
            for fragment in self._receive(min(0.5, deadline - time.monotonic())):
                result.extend(fragment)
                if len(result) > wire_expected:
                    raise ValueError(f"{label} response exceeded {wire_expected} wire bytes")
        if len(result) < wire_expected and expected > 4_096:
            # TT 2.61 can retain a final response fragment smaller than its
            # 212-byte stream payload.  Queue exactly one fixed-size read-only
            # command-6 response behind it so the pending table tail crosses
            # the packet threshold.  Only the exact declared table envelope
            # is consumed; this session stops before using the drain reply.
            self.local_stream = (self.local_stream + 1) & 0xFF
            self._send_payload(
                service_stream_data(
                    EDITOR_REMOTE,
                    editor_get_addressable_slots(),
                    stream_sequence=self.local_stream,
                    receive_window=self.advertised_receive_window,
                    local_id=EDITOR_LOCAL_ID,
                    flush=True,
                ),
                "symbol_table_read_only_drain",
            )
            drain_deadline = time.monotonic() + 3.0
            while len(result) < wire_expected and time.monotonic() < drain_deadline:
                for fragment in self._receive(min(0.5, drain_deadline - time.monotonic())):
                    result.extend(fragment)
            if len(result) > wire_expected:
                self.transcript.append({
                    "direction": "host",
                    "kind": "discarded_read_only_drain_prefix",
                    "bytes": len(result) - wire_expected,
                })
                del result[wire_expected:]
        if len(result) != wire_expected:
            raise TimeoutError(
                f"{label} returned {len(result)} of {wire_expected} wire bytes"
            )
        return parse_editor_wire_response(bytes(result), expected, label)

    def exchange_raw(self, request: bytes, label: str, max_bytes: int = 256) -> bytes:
        """Send one bounded request and retain every shared-service reply."""
        validate_read_only_request(request)
        self.local_stream = (self.local_stream + 1) & 0xFF
        self._send_payload(
            service_stream_data(
                EDITOR_REMOTE,
                request,
                stream_sequence=self.local_stream,
                receive_window=self.advertised_receive_window,
                local_id=EDITOR_LOCAL_ID,
                flush=True,
            ),
            label,
        )
        result = b"".join(self._receive(2.0))
        if len(result) > max_bytes:
            raise ValueError(f"{label} shared reply exceeded {max_bytes} bytes")
        return result

    def close(self) -> None:
        self.local_stream = (self.local_stream + 1) & 0xFF
        self._send_payload(
            service_stream_control(
                EDITOR_REMOTE,
                flags=0x02,
                stream_sequence=self.local_stream,
                receive_window=self.advertised_receive_window,
                local_id=EDITOR_LOCAL_ID,
            ),
            "stream_fin",
        )
        final_outer = self.local_outer
        self._receive(1.0)
        if self.peer_acknowledged_local_outer != final_outer:
            raise TimeoutError(
                f"peer acknowledged outer sequence {self.peer_acknowledged_local_outer}, "
                f"expected final sequence {final_outer}"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--symbol-table",
        type=Path,
        default=Path("evidence/derived/firmware/phase6/firmware-261-symbols.bin"),
    )
    parser.add_argument(
        "--shared-service-discovery",
        action="store_true",
        help="retain every bounded reply while identifying the editor lifecycle",
    )
    parser.add_argument(
        "--guitar-flow-property",
        choices=[name for _, name in GUITAR_FLOW_PROPERTIES],
        help="read only one known GuitarProc property after the common inventory gates",
    )
    args = parser.parse_args()
    json_path, bin_path = output_paths(args.output)
    expected_table = args.symbol_table.read_bytes()
    if len(expected_table) != SYMBOL_SIZE or hashlib.sha256(expected_table).hexdigest() != SYMBOL_SHA256:
        raise ValueError("local symbol table does not match the pinned TT table")
    names = parse_symbols(expected_table)

    sock = make_rfcomm_socket()
    started = time.monotonic()
    try:
        connect_with_deadline(sock, (ADDRESS, CHANNEL))
    except BaseException as error:
        sock.close()
        write_connect_failure(
            json_path, address=ADDRESS, channel=CHANNEL, started=started, error=error
        )
        raise

    session: ReadOnlyEditorSession | None = None
    iap_started = False
    failure: BaseException | None = None
    report: dict[str, object] = {}
    table = b""
    acquired_table = b""
    try:
        sock.sendall(b"IAP x OK")
        startup = bytearray(receive_for(sock, 1.25))
        sock.sendall(b"IAP x START")
        iap_started = True
        startup.extend(receive_for(sock, 1.25))
        session = ReadOnlyEditorSession(sock)
        session.parser.feed(startup)
        session.open()

        if args.shared_service_discovery:
            discovery = {
                "command_1_hex": session.exchange_raw(
                    editor_get_version(), "shared_command_1"
                ).hex(),
                "command_4_hex": session.exchange_raw(
                    EditorCommand(4, struct.pack("<I", SYMBOL_CRC32)).pack(),
                    "shared_command_4",
                ).hex(),
                "command_5_hex": session.exchange_raw(
                    editor_get_num_addressable_slots(), "shared_command_5"
                ).hex(),
            }
            report = {
                "verified": True,
                "read_only": True,
                "scope": "editor-endpoint-discovery",
                "address": ADDRESS,
                "channel": CHANNEL,
                "replies": discovery,
                "mutating_commands_sent": [],
                "transcript": session.transcript,
            }
            raise StopIteration

        version = struct.unpack("<I", session.transaction(editor_get_version(), 4, "get_version"))[0]
        if version != TT_261_WIRE_VERSION:
            raise ValueError(f"unexpected editor firmware version 0x{version:08x}")
        table_size = struct.unpack(
            "<I",
            session.transaction(editor_get_symbol_table_size(), 4, "symbol_table_size"),
        )[0]
        if table_size < 8 or table_size > MAX_SYMBOL_TABLE_SIZE:
            raise ValueError(f"symbol table size {table_size} exceeds acquisition bounds")
        if table_size != len(expected_table):
            raise ValueError(
                f"device table size {table_size} does not match extracted image-5 table "
                f"size {len(expected_table)}"
            )
        # Command 3 is defective on TT 2.61: its response is 181 bytes larger
        # than the service's stream buffer and deadlocks the service writer.
        # Use the exact table extracted from this device's SHA-pinned firmware
        # image 5; command 2 and command 4 independently validate its size and
        # CRC against the running firmware before any indexed read.
        table = expected_table
        names = parse_symbols(table)
        table_crc = zlib.crc32(table) & 0xFFFFFFFF
        handshake = session.transaction(
            EditorCommand(4, struct.pack("<I", table_crc)).pack(), 4, "handshake"
        )
        if struct.unpack("<i", handshake)[0] != 0:
            raise ValueError("symbol-table handshake failed")
        count = struct.unpack(
            "<I", session.transaction(editor_get_num_addressable_slots(), 4, "slot_count")
        )[0]
        if count > MAX_SLOTS:
            raise ValueError("addressable slot count exceeds bound")
        raw_slots = session.transaction(editor_get_addressable_slots(), count * 4, "slots")
        slots = list(struct.unpack(f"<{count}I", raw_slots)) if count else []
        sentinel_present = bool(slots and slots[0] == 0xFFFFFFFF)
        addressable_slots = slots[1:] if sentinel_present else slots
        if 0xFFFFFFFF in addressable_slots or any(slot >= len(names) for slot in addressable_slots):
            raise ValueError("slot ID is outside the pinned symbol table")
        models = []
        for slot in addressable_slots:
            body = session.transaction(
                editor_query_current_dsp_model(slot), 8, f"current_model_{slot}"
            )
            result, model = struct.unpack("<iI", body)
            if result != 0 or model >= len(names):
                raise ValueError(f"invalid current-model reply for slot {slot}")
            models.append({
                "slot": slot,
                "slot_name": names[slot],
                "model": model,
                "model_name": names[model],
            })
        parameters = []
        if GUITAR_FLOW_SLOT not in addressable_slots:
            raise ValueError("GuitarProc slot is absent from the addressable routing list")
        selected_properties = GUITAR_FLOW_PROPERTIES
        if args.guitar_flow_property is not None:
            selected_properties = tuple(
                item for item in GUITAR_FLOW_PROPERTIES if item[1] == args.guitar_flow_property
            )
        for parameter, parameter_name in selected_properties:
            body = session.transaction(
                editor_get_dsp_model_param(GUITAR_FLOW_SLOT, parameter),
                12,
                f"guitar_flow_parameter_{parameter_name}",
            )
            parameters.append({
                "slot": GUITAR_FLOW_SLOT,
                "slot_name": names[GUITAR_FLOW_SLOT],
                "parameter": parameter,
                "parameter_name": parameter_name,
                **parse_typed_parameter(body),
            })
        report = {
            "verified": True,
            "read_only": True,
            "address": ADDRESS,
            "channel": CHANNEL,
            "editor_version": version,
            "symbol_table_size": len(table),
            "symbol_table_sha256": hashlib.sha256(table).hexdigest(),
            "symbol_table_crc32": f"0x{zlib.crc32(table) & 0xFFFFFFFF:08x}",
            "symbol_table_source": "sha-pinned-device-image-5",
            "slot_count": count,
            "slot_sentinel": "0xffffffff" if sentinel_present else None,
            "slots": models,
            "guitar_flow_parameters": parameters,
            "mutating_commands_sent": [],
            "transcript": session.transcript,
        }
    except StopIteration:
        pass
    except BaseException as error:
        failure = error
    finally:
        if session is not None:
            try:
                session.close()
            except BaseException as close_error:
                if failure is None:
                    failure = close_error
        if iap_started:
            try:
                sock.sendall(b"IAP x STOP")
                time.sleep(0.25)
            except Exception:
                pass
        sock.close()

    json_path.parent.mkdir(parents=True, exist_ok=True)
    if failure is not None:
        failure_report = {
            "verified": False,
            "read_only": True,
            "status": "connected_inventory_failed",
            "address": ADDRESS,
            "channel": CHANNEL,
            "error_type": type(failure).__name__,
            "error": str(failure),
            "mutating_commands_sent": [],
            "transcript": session.transcript if session is not None else [],
        }
        json_path.write_text(json.dumps(failure_report, indent=2) + "\n")
        raise failure
    encoded = json.dumps(report, indent=2).encode() + b"\n"
    json_path.write_bytes(encoded)
    # Shared-service discovery intentionally captures bounded raw replies and
    # does not acquire a symbol table.  Do not create a zero-byte .bin that
    # could be mistaken for an acquisition.
    if acquired_table:
        bin_path.write_bytes(acquired_table)
    print(json.dumps({key: value for key, value in report.items() if key != "transcript"}, indent=2))


if __name__ == "__main__":
    main()
