import hashlib
from pathlib import Path
import struct
import sys
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from amplifi_protocol import LinkPacketStream, editor_stream_open, service_stream_data
from probe_amplifi_rfcomm_inventory import (
    ReadOnlyEditorSession,
    SYMBOL_CRC32,
    SYMBOL_SHA256,
    SYMBOL_SIZE,
    parse_editor_wire_response,
    parse_typed_parameter,
    parse_symbols,
    validate_read_only_request,
)


def test_pinned_symbol_table_parses_completely() -> None:
    data = (ROOT / "evidence/derived/firmware/phase6/firmware-261-symbols.bin").read_bytes()
    names = parse_symbols(data)
    assert len(data) == SYMBOL_SIZE
    assert hashlib.sha256(data).hexdigest() == SYMBOL_SHA256
    assert zlib.crc32(data) & 0xFFFFFFFF == SYMBOL_CRC32
    assert len(names) == 944
    assert names[0] == "Gain"


def test_parser_handles_type2_syn_and_type1_data() -> None:
    syn = ReadOnlyEditorSession._router(editor_stream_open())
    assert syn is not None
    assert syn[0].message_type == 2
    assert syn[1].flags == 0x21
    data = ReadOnlyEditorSession._router(
        service_stream_data(0x03EF, b"abcd", stream_sequence=9)
    )
    assert data is not None
    assert data[0].message_type == 1
    assert data[1].sequence == 9
    assert data[2] == b"abcd"

    flushed = ReadOnlyEditorSession._router(
        service_stream_data(0x03EF, b"abcd", stream_sequence=10, flush=True)
    )
    assert flushed is not None
    assert flushed[1].flags == 0x0C



def test_symbol_parser_rejects_corruption() -> None:
    data = bytearray((ROOT / "evidence/incoming/defaultSymbolTable_TT.bin").read_bytes())
    data[-2] ^= 1
    with pytest.raises(ValueError, match="CRC32"):
        parse_symbols(bytes(data))


def test_request_allowlist_rejects_model_load_and_setter() -> None:
    assert validate_read_only_request(b"\x01\0\0\0\x01\0\0\0") == 1
    with pytest.raises(ValueError, match="not in the read-only allowlist"):
        validate_read_only_request(b"\x08\0\0\0\x01\0\0\0")
    with pytest.raises(ValueError, match="not in the read-only allowlist"):
        validate_read_only_request(b"\x0a\0\0\0\x01\0\0\0")


def test_request_allowlist_rejects_wrong_read_body_size() -> None:
    with pytest.raises(ValueError, match="expected 4"):
        validate_read_only_request(b"\x07\0\0\0\x01\0\0\0")


def test_symbol_table_drain_command_is_fixed_read_only_command_6() -> None:
    from amplifi_protocol import editor_get_addressable_slots

    assert validate_read_only_request(editor_get_addressable_slots()) == 6


def test_tt_routing_sentinel_is_not_a_symbol_id() -> None:
    raw = [0xFFFFFFFF, 0x254, 0x24B]
    sentinel_present = bool(raw and raw[0] == 0xFFFFFFFF)
    addressable = raw[1:] if sentinel_present else raw
    assert sentinel_present
    assert addressable == [0x254, 0x24B]


def test_normal_editor_response_requires_envelope_and_body() -> None:
    wire = b"\x01\0\0\0\x04\0\0\0\x47\x3f\0\0"
    assert parse_editor_wire_response(wire, 4, "size") == b"\x47\x3f\0\0"
    with pytest.raises(ValueError, match="expected 12"):
        parse_editor_wire_response(wire[:4], 4, "size")


def test_typed_parameter_parser_preserves_bits_and_decodes_wire_types() -> None:
    integer = parse_typed_parameter(struct.pack("<iII", 0, 2, 99))
    assert integer == {
        "wire_tag": 2,
        "value_bits": "0x00000063",
        "interpretation": "integer_or_symbol",
        "value": 99,
    }
    assert parse_typed_parameter(struct.pack("<iII", 0, 3, 1))["value"] is True
    value = parse_typed_parameter(struct.pack("<iI f", 0, 4, 0.5))
    assert value["interpretation"] == "float32"
    assert value["value"] == 0.5
    unresolved = parse_typed_parameter(struct.pack("<iII", 0, 17, 0xDEADBEEF))
    assert unresolved["wire_tag"] == 17
    assert unresolved["value"] is None
    with pytest.raises(ValueError, match="result -6"):
        parse_typed_parameter(struct.pack("<iII", -6, 1, 0))


class AckSocket:
    def __init__(self) -> None:
        self.sent: list[bytes] = []

    def sendall(self, wire: bytes) -> None:
        self.sent.append(wire)


def test_consumed_data_advances_cumulative_receive_credit() -> None:
    sock = AckSocket()
    session = ReadOnlyEditorSession(sock)
    session.local_stream = 3
    session.advertised_receive_window = 512
    session._ack_consumed_data(4)
    packet = LinkPacketStream().feed(sock.sent[-1])[0]
    decoded = session._router(packet.payload)
    assert decoded is not None
    assert decoded[1].flags == 0x10
    assert decoded[1].sequence == 4
    assert decoded[1].receive_window == 516
    session._ack_consumed_data(8)
    packet = LinkPacketStream().feed(sock.sent[-1])[0]
    decoded = session._router(packet.payload)
    assert decoded is not None
    assert decoded[1].receive_window == 524


def test_completed_outer_packets_advance_cumulative_packet_credit() -> None:
    sock = AckSocket()
    session = ReadOnlyEditorSession(sock)
    assert session.advertised_outer_credit == 8
    session.peer_outer = 3
    session._complete_outer_packet()
    session._send_outer_ack()
    first = LinkPacketStream().feed(sock.sent[-1])[0]
    assert first.header.field3 == 0
    assert first.header.sequence == 3
    assert first.header.acknowledgement == 9
    session._complete_outer_packet()
    session._send_payload(b"test", "test")
    second = LinkPacketStream().feed(sock.sent[-1])[0]
    assert second.header.acknowledgement == 10


def test_outer_sequence_never_advances_or_releases_credit_across_gap() -> None:
    session = ReadOnlyEditorSession(AckSocket())
    assert session._accept_outer_sequence(1)
    assert session.peer_outer == 1
    assert session.advertised_outer_credit == 9
    assert not session._accept_outer_sequence(3)
    assert session.peer_outer == 1
    assert session.advertised_outer_credit == 9
    assert session._accept_outer_sequence(2)
    assert session.peer_outer == 2
    assert session.advertised_outer_credit == 10
    assert not session._accept_outer_sequence(2)


def test_close_requires_peer_acknowledgement(monkeypatch: pytest.MonkeyPatch) -> None:
    session = ReadOnlyEditorSession(AckSocket())
    monkeypatch.setattr(session, "_receive", lambda _duration: [])
    with pytest.raises(TimeoutError, match="expected final sequence"):
        session.close()


def test_close_accepts_exact_peer_acknowledgement(monkeypatch: pytest.MonkeyPatch) -> None:
    session = ReadOnlyEditorSession(AckSocket())

    def acknowledge(_duration: float) -> list[bytes]:
        session.peer_acknowledged_local_outer = session.local_outer
        return []

    monkeypatch.setattr(session, "_receive", acknowledge)
    session.close()
