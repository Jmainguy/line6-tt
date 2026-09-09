import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

from tools.amplifi_protocol import (
    HeaderStream,
    EditorCommand,
    EditorResponse,
    LinkHeader,
    LinkPacketStream,
    RouterHeader,
    StreamHeader,
    crc16,
    editor_stream_open,
    editor_stream_data,
    editor_stream_close,
    firmware_stream_open,
    editor_get_dsp_model_param,
    editor_set_dsp_model_param,
    editor_get_num_addressable_slots,
    editor_get_symbol_table,
    editor_get_symbol_table_size,
    editor_symbol_table_handshake,
    editor_get_version,
    editor_query_current_dsp_model,
    link_packet,
)


class CrcTests(unittest.TestCase):
    def test_standard_check_vector(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)


class HeaderTests(unittest.TestCase):
    def test_known_empty_header_vector(self):
        # Independently reproducible from the recovered wire layout and CRC.
        wire = LinkHeader().pack()
        self.assertEqual(wire.hex(), "55550000000000000000aef8")
        self.assertEqual(LinkHeader.unpack(wire), LinkHeader())

    def test_nonempty_round_trip(self):
        header = LinkHeader(0, 1, 2, 3, 0x1234, 0xABCD)
        self.assertEqual(LinkHeader.unpack(header.pack()), header)

    def test_crc_corruption_is_rejected(self):
        wire = bytearray(LinkHeader().pack())
        wire[5] ^= 1
        with self.assertRaisesRegex(ValueError, "CRC"):
            LinkHeader.unpack(bytes(wire))

    def test_stream_resynchronizes(self):
        first = LinkHeader(sequence=4)
        second = LinkHeader(sequence=5)
        parser = HeaderStream()
        self.assertEqual(parser.feed(b"noise\x55"), [])
        self.assertEqual(parser.feed(first.pack()[1:7]), [])
        self.assertEqual(parser.feed(first.pack()[7:] + second.pack()), [first, second])

    def test_link_packet_round_trip_header(self):
        payload = editor_stream_open()
        wire = link_packet(payload)
        header = LinkHeader.unpack(wire[:12])
        self.assertEqual(header.payload_length, len(payload))
        self.assertEqual(header.payload_crc, crc16(payload))
        self.assertEqual(wire[12:], payload)

    def test_empty_link_packet_uses_native_zero_payload_crc(self):
        wire = link_packet(b"", flags=2, sequence=2, acknowledgement=8)
        self.assertEqual(LinkHeader.unpack(wire).payload_crc, 0)
        self.assertEqual(LinkPacketStream().feed(wire)[0].payload, b"")

    def test_packet_stream_handles_noise_fragmentation_and_payload_sync(self):
        first_payload = b"abc\x55\x55def"
        first = link_packet(first_payload, flags=1, sequence=2, acknowledgement=8)
        second = link_packet(b"", flags=2, sequence=2, acknowledgement=8)
        parser = LinkPacketStream()
        self.assertEqual(parser.feed(b"noise" + first[:9]), [])
        packets = parser.feed(first[9:] + second)
        self.assertEqual([packet.payload for packet in packets], [first_payload, b""])
        self.assertEqual([packet.header.field3 for packet in packets], [1, 2])

    def test_packet_stream_rejects_bad_payload_crc_and_resynchronizes(self):
        bad = bytearray(link_packet(b"bad", flags=1))
        bad[-1] ^= 1
        good = link_packet(b"good", flags=2)
        parser = LinkPacketStream()
        packets = parser.feed(bytes(bad) + good)
        self.assertEqual([packet.payload for packet in packets], [b"good"])


class MessageRouterTests(unittest.TestCase):
    def test_router_header_known_vector(self):
        header = RouterHeader(1, 8, 0x0203, 0x03EF)
        self.assertEqual(header.pack().hex(), "080000180302ef03")
        self.assertEqual(RouterHeader.unpack(header.pack()), header)

    def test_stream_open_known_vector(self):
        stream = StreamHeader(0x21, 1, 4096)
        self.assertEqual(stream.pack().hex(), "0001002100100000")
        self.assertEqual(StreamHeader.unpack(stream.pack()), stream)
        self.assertEqual(
            editor_stream_open().hex(),
            "0c0000280302ef030000e4000001002100100000",
        )

    def test_firmware_stream_open_differs_only_by_destination(self):
        editor = editor_stream_open()
        firmware = firmware_stream_open()
        self.assertEqual(editor[:6], firmware[:6])
        self.assertEqual(firmware[6:8], b"\xed\x03")
        self.assertEqual(editor[8:], firmware[8:])

    def test_editor_stream_data_known_vector(self):
        self.assertEqual(
            editor_stream_data(editor_get_version(), stream_sequence=2).hex(),
            "100000180302ef0300020004001000000100000001000000",
        )

    def test_editor_stream_close_known_vector(self):
        self.assertEqual(
            editor_stream_close(stream_sequence=3).hex(),
            "080000180302ef030003000200100000",
        )


class EditorCommandTests(unittest.TestCase):
    def test_empty_commands(self):
        self.assertEqual(editor_get_version().hex(), "0100000001000000")
        self.assertEqual(editor_get_symbol_table_size().hex(), "0200000001000000")
        self.assertEqual(editor_get_symbol_table().hex(), "0300000001000000")
        self.assertEqual(editor_get_num_addressable_slots().hex(), "0500000001000000")

    def test_read_commands(self):
        query = editor_query_current_dsp_model(0x12345678)
        self.assertEqual(query.hex(), "070000000100000078563412")
        get_param = editor_get_dsp_model_param(2, 9)
        self.assertEqual(get_param.hex(), "09000000010000000200000009000000")
        setter = editor_set_dsp_model_param(2, 9, 4, 0x3F000000)
        self.assertEqual(
            setter.hex(), "0a000000010000000200000009000000040000000000003f"
        )

    def test_request_and_response_round_trips(self):
        command = EditorCommand(7, b"abcd")
        self.assertEqual(EditorCommand.unpack(command.pack()), command)
        response = EditorResponse(b"abcd")
        self.assertEqual(EditorResponse.unpack(response.pack()), response)
        with self.assertRaisesRegex(ValueError, "length"):
            EditorResponse.unpack(response.pack()[:-1])
        with self.assertRaisesRegex(ValueError, "message type"):
            EditorCommand.unpack(b"\x07\0\0\0\x02\0\0\0")

    def test_tt_symbol_table_handshake_vector(self):
        table = (ROOT / "evidence/incoming/defaultSymbolTable_TT.bin").read_bytes()
        self.assertEqual(
            editor_symbol_table_handshake(table).hex(),
            "040000000100000073c6a147",
        )


if __name__ == "__main__":
    unittest.main()
