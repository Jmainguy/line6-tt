#!/usr/bin/env python3
"""Evidence-backed primitives for AMPLIFi's robust serial transport.

Only the fixed 12-byte link header is represented here.  Names for fields whose
semantics are not yet proven are deliberately neutral.  See the evidence ledger.
"""

from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib


SYNC = b"\x55\x55"
HEADER_SIZE = 12
ROUTER_HEADER_SIZE = 8
STREAM_HEADER_SIZE = 8
EDITOR_HEADER_SIZE = 8
EDITOR_MESSAGE_TYPE_SYNC = 1

EDITOR_GET_VERSION = 1
EDITOR_GET_SYMBOL_TABLE_SIZE = 2
EDITOR_GET_SYMBOL_TABLE = 3
EDITOR_HANDSHAKE = 4
EDITOR_GET_NUM_ADDRESSABLE_SLOTS = 5
EDITOR_GET_ADDRESSABLE_SLOTS = 6
EDITOR_QUERY_CURRENT_DSP_MODEL = 7
EDITOR_LOAD_DSP_MODEL = 8
EDITOR_GET_DSP_MODEL_PARAM = 9
EDITOR_SET_DSP_MODEL_PARAM = 10


def crc16(data: bytes, initial: int = 0xFFFF) -> int:
    """Line 6 CRC routine (equivalent to CRC-16/CCITT-FALSE)."""
    crc = initial & 0xFFFF
    for byte in data:
        x = byte ^ (crc >> 8)
        x ^= x >> 4
        crc = ((crc << 8) ^ x ^ (x << 12) ^ (x << 5)) & 0xFFFF
    return crc


@dataclass(frozen=True)
class LinkHeader:
    """Fixed robust-channel header, retaining uncertain field semantics."""

    field2: int = 0
    field3: int = 0
    sequence: int = 0
    acknowledgement: int = 0
    payload_length: int = 0
    payload_crc: int = 0

    def pack(self) -> bytes:
        values = (self.field2, self.field3, self.sequence, self.acknowledgement)
        if any(not 0 <= value <= 0xFF for value in values):
            raise ValueError("byte fields must be between 0 and 255")
        if not 0 <= self.payload_length <= 0xFFFF:
            raise ValueError("payload_length must be between 0 and 65535")
        if not 0 <= self.payload_crc <= 0xFFFF:
            raise ValueError("payload_crc must be between 0 and 65535")
        header = bytearray(
            struct.pack(
                "<2sBBBBHHH",
                SYNC,
                self.field2,
                self.field3,
                self.sequence,
                self.acknowledgement,
                self.payload_length,
                self.payload_crc,
                0,
            )
        )
        struct.pack_into("<H", header, 10, crc16(header))
        return bytes(header)

    @classmethod
    def unpack(cls, wire: bytes) -> "LinkHeader":
        if len(wire) != HEADER_SIZE:
            raise ValueError(f"header must be exactly {HEADER_SIZE} bytes")
        sync, field2, field3, sequence, acknowledgement, length, data_crc, stored_crc = (
            struct.unpack("<2sBBBBHHH", wire)
        )
        if sync != SYNC:
            raise ValueError("invalid sync word")
        check = bytearray(wire)
        check[10:12] = b"\0\0"
        calculated = crc16(check)
        if calculated != stored_crc:
            raise ValueError(
                f"invalid header CRC: stored=0x{stored_crc:04x}, "
                f"calculated=0x{calculated:04x}"
            )
        return cls(field2, field3, sequence, acknowledgement, length, data_crc)


class HeaderStream:
    """Incrementally recover valid headers from a noisy byte stream."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[LinkHeader]:
        self.buffer.extend(data)
        found: list[LinkHeader] = []
        while True:
            start = self.buffer.find(SYNC)
            if start < 0:
                self.buffer[:] = self.buffer[-1:] if self.buffer.endswith(b"\x55") else b""
                break
            if start:
                del self.buffer[:start]
            if len(self.buffer) < HEADER_SIZE:
                break
            candidate = bytes(self.buffer[:HEADER_SIZE])
            try:
                found.append(LinkHeader.unpack(candidate))
                del self.buffer[:HEADER_SIZE]
            except ValueError:
                del self.buffer[0]
        return found


@dataclass(frozen=True)
class LinkPacket:
    header: LinkHeader
    payload: bytes


class LinkPacketStream:
    """Incrementally recover complete, CRC-valid robust-channel packets."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[LinkPacket]:
        self.buffer.extend(data)
        found: list[LinkPacket] = []
        while True:
            start = self.buffer.find(SYNC)
            if start < 0:
                self.buffer[:] = self.buffer[-1:] if self.buffer.endswith(b"\x55") else b""
                break
            if start:
                del self.buffer[:start]
            if len(self.buffer) < HEADER_SIZE:
                break
            try:
                header = LinkHeader.unpack(bytes(self.buffer[:HEADER_SIZE]))
            except ValueError:
                del self.buffer[0]
                continue
            total = HEADER_SIZE + header.payload_length
            if len(self.buffer) < total:
                break
            payload = bytes(self.buffer[HEADER_SIZE:total])
            expected_payload_crc = crc16(payload) if payload else 0
            if expected_payload_crc != header.payload_crc:
                del self.buffer[0]
                continue
            found.append(LinkPacket(header, payload))
            del self.buffer[:total]
        return found


@dataclass(frozen=True)
class RouterHeader:
    """Eight-byte McBSP message-router header used inside the link channel."""

    message_type: int
    payload_length: int
    source: int
    destination: int
    protocol: int = 2

    def pack(self) -> bytes:
        if not 0 <= self.message_type <= 0xF:
            raise ValueError("message_type must fit in four bits")
        if not 0 <= self.protocol <= 3:
            raise ValueError("protocol must fit in two bits")
        for name, value in (
            ("payload_length", self.payload_length),
            ("source", self.source),
            ("destination", self.destination),
        ):
            if not 0 <= value <= 0xFFFF:
                raise ValueError(f"{name} must fit in 16 bits")
        word0 = (self.message_type << 28) | (self.protocol << 26) | self.payload_length
        word1 = self.source | (self.destination << 16)
        return struct.pack("<II", word0, word1)

    @classmethod
    def unpack(cls, wire: bytes) -> "RouterHeader":
        if len(wire) != ROUTER_HEADER_SIZE:
            raise ValueError(f"router header must be exactly {ROUTER_HEADER_SIZE} bytes")
        word0, word1 = struct.unpack("<II", wire)
        return cls(
            message_type=word0 >> 28,
            protocol=(word0 >> 26) & 3,
            payload_length=word0 & 0xFFFF,
            source=word1 & 0xFFFF,
            destination=word1 >> 16,
        )


@dataclass(frozen=True)
class StreamHeader:
    """Eight-byte reliable-stream header nested after a router header."""

    flags: int
    sequence: int
    receive_window: int

    def pack(self) -> bytes:
        if not 0 <= self.flags <= 0xFF or not 0 <= self.sequence <= 0xFF:
            raise ValueError("flags and sequence must fit in one byte")
        if not 0 <= self.receive_window <= 0xFFFFFFFF:
            raise ValueError("receive_window must fit in 32 bits")
        return struct.pack("<II", (self.flags << 24) | (self.sequence << 8), self.receive_window)

    @classmethod
    def unpack(cls, wire: bytes) -> "StreamHeader":
        if len(wire) != STREAM_HEADER_SIZE:
            raise ValueError(f"stream header must be exactly {STREAM_HEADER_SIZE} bytes")
        word0, window = struct.unpack("<II", wire)
        return cls(flags=word0 >> 24, sequence=(word0 >> 8) & 0xFF, receive_window=window)


def service_stream_open(
    destination: int, *, local_id: int = 3, maximum_packet_size: int = 228
) -> bytes:
    """Construct the APK's initial reliable-stream connect for a router service.

    ``L6BspMsgPort::open`` requests registration with ``local_id | 0x2000``.
    That high byte controls registration, but ``MsgPortManager_GetFullLocalAddress``
    discards it and combines the low port byte with this channel's 0x0200 node
    prefix.  ``MsgPort_PrepareTransportHeader`` then copies the resulting 0x02xx
    address into the router source field.
    """
    if not 0 <= local_id <= 0x1FFF:
        raise ValueError("local_id must fit below the 0x2000 endpoint flag")
    if not 0 <= maximum_packet_size <= 0xFFFF:
        raise ValueError("maximum_packet_size must fit in 16 bits")
    # MsgPort_Stream_Connect's first deferred send takes the SYN path at
    # 0x1008e0. Unlike subsequent type-1 stream packets, it uses router type 2
    # and prefixes the stream header with the channel's 16-bit maximum packet
    # size in the high half of a little-endian word. The live peer advertises
    # the same 0x00e4 limit in its reverse-direction connect response.
    stream = struct.pack("<I", maximum_packet_size << 16) + StreamHeader(
        flags=0x21, sequence=1, receive_window=4096
    ).pack()
    router = RouterHeader(
        message_type=2,
        payload_length=len(stream),
        source=local_id | 0x0200,
        destination=destination,
    ).pack()
    return router + stream


def editor_stream_open() -> bytes:
    """Construct the APK's initial editor-service stream-connect message."""
    return service_stream_open(0x03EF)


def firmware_stream_open() -> bytes:
    """Construct the APK's initial firmware-service stream-open message."""
    return service_stream_open(0x03ED)


def service_stream_data(
    destination: int, data: bytes, *, stream_sequence: int, receive_window: int = 4096,
    local_id: int = 3, flush: bool = False,
) -> bytes:
    """Encode one native MsgPort reliable-stream data message.

    The native deferred send task sets stream flag 0x04 when bytes are present,
    writes the current stream sequence and receive window, and includes the
    eight-byte stream header in the router payload length.
    """
    stream = StreamHeader(
        flags=0x04 | (0x08 if flush else 0),
        sequence=stream_sequence,
        receive_window=receive_window,
    ).pack()
    router = RouterHeader(
        message_type=1,
        payload_length=len(stream) + len(data),
        source=local_id | 0x0200,
        destination=destination,
    ).pack()
    return router + stream + data


def service_stream_control(
    destination: int, *, flags: int, stream_sequence: int,
    receive_window: int = 4096, local_id: int = 3,
) -> bytes:
    """Encode a native header-only reliable-stream control message."""
    stream = StreamHeader(
        flags=flags, sequence=stream_sequence, receive_window=receive_window
    ).pack()
    router = RouterHeader(
        message_type=1, payload_length=len(stream), source=local_id | 0x0200,
        destination=destination,
    ).pack()
    return router + stream


def editor_stream_data(data: bytes, *, stream_sequence: int) -> bytes:
    return service_stream_data(0x03EF, data, stream_sequence=stream_sequence)


def editor_stream_close(*, stream_sequence: int) -> bytes:
    """Encode the native reliable-stream FIN sent before outer IAP STOP.

    ``MsgPort_Stream_Close`` moves connected state 3 to closing state 11 and
    queues control flag 0x02.  The deferred sender uses the ordinary type-1
    header-only form, including the current stream sequence and receive window.
    """
    return service_stream_control(0x03EF, flags=0x02, stream_sequence=stream_sequence)


def link_packet(
    payload: bytes, *, flags: int = 0, sequence: int = 0, acknowledgement: int = 0
) -> bytes:
    """Wrap one payload in the APK's robust-serial packet format."""
    header = LinkHeader(
        field2=0,
        field3=flags,
        sequence=sequence,
        acknowledgement=acknowledgement,
        payload_length=len(payload),
        # The native transport writes zero, rather than CRC16(empty), for its
        # header-only acknowledgement packets.
        payload_crc=crc16(payload) if payload else 0,
    )
    return header.pack() + payload


@dataclass(frozen=True)
class EditorCommand:
    """ToneMatch editor request: command ID, input-message type, then body."""

    command_id: int
    body: bytes = b""
    message_type: int = EDITOR_MESSAGE_TYPE_SYNC

    def pack(self) -> bytes:
        if not 0 <= self.command_id <= 0xFFFFFFFF:
            raise ValueError("command_id must fit in 32 bits")
        if not 0 <= self.message_type <= 0xFFFFFFFF:
            raise ValueError("message_type must fit in 32 bits")
        return struct.pack("<II", self.command_id, self.message_type) + self.body

    @classmethod
    def unpack(cls, wire: bytes) -> "EditorCommand":
        if len(wire) < EDITOR_HEADER_SIZE:
            raise ValueError("editor command is shorter than its 8-byte header")
        command_id, message_type = struct.unpack_from("<II", wire)
        if message_type != EDITOR_MESSAGE_TYPE_SYNC:
            raise ValueError("unsupported editor input-message type")
        return cls(command_id, wire[EDITOR_HEADER_SIZE:], message_type)


@dataclass(frozen=True)
class EditorResponse:
    """ToneMatch editor response: output-message type, body length, then body."""

    body: bytes = b""
    message_type: int = EDITOR_MESSAGE_TYPE_SYNC

    def pack(self) -> bytes:
        if not 0 <= self.message_type <= 0xFFFFFFFF:
            raise ValueError("message_type must fit in 32 bits")
        return struct.pack("<II", self.message_type, len(self.body)) + self.body

    @classmethod
    def unpack(cls, wire: bytes) -> "EditorResponse":
        if len(wire) < EDITOR_HEADER_SIZE:
            raise ValueError("editor response is shorter than its 8-byte header")
        message_type, body_length = struct.unpack_from("<II", wire)
        if message_type != EDITOR_MESSAGE_TYPE_SYNC:
            raise ValueError("unsupported editor output-message type")
        if len(wire) != EDITOR_HEADER_SIZE + body_length:
            raise ValueError("editor response body length does not match header")
        return cls(wire[EDITOR_HEADER_SIZE:], message_type)


def editor_get_version() -> bytes:
    return EditorCommand(EDITOR_GET_VERSION).pack()


def editor_get_symbol_table_size() -> bytes:
    return EditorCommand(EDITOR_GET_SYMBOL_TABLE_SIZE).pack()


def editor_get_symbol_table() -> bytes:
    return EditorCommand(EDITOR_GET_SYMBOL_TABLE).pack()


def editor_get_num_addressable_slots() -> bytes:
    return EditorCommand(EDITOR_GET_NUM_ADDRESSABLE_SLOTS).pack()


def editor_get_addressable_slots() -> bytes:
    return EditorCommand(EDITOR_GET_ADDRESSABLE_SLOTS).pack()


def editor_symbol_table_handshake(symbol_table: bytes) -> bytes:
    """Build command 4 exactly as the Android client does from the raw table."""
    return EditorCommand(
        EDITOR_HANDSHAKE, struct.pack("<I", zlib.crc32(symbol_table) & 0xFFFFFFFF)
    ).pack()


def editor_query_current_dsp_model(slot_symbol_id: int) -> bytes:
    return EditorCommand(
        EDITOR_QUERY_CURRENT_DSP_MODEL, struct.pack("<I", slot_symbol_id)
    ).pack()


def editor_get_dsp_model_param(slot_symbol_id: int, parameter_symbol_id: int) -> bytes:
    return EditorCommand(
        EDITOR_GET_DSP_MODEL_PARAM,
        struct.pack("<II", slot_symbol_id, parameter_symbol_id),
    ).pack()


def editor_set_dsp_model_param(
    slot_symbol_id: int,
    parameter_symbol_id: int,
    wire_tag: int,
    value_bits: int,
) -> bytes:
    """Build the stock editor's exact four-word command-10 request."""
    return EditorCommand(
        EDITOR_SET_DSP_MODEL_PARAM,
        struct.pack("<IIII", slot_symbol_id, parameter_symbol_id, wire_tag, value_bits),
    ).pack()
