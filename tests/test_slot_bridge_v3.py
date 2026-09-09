import hashlib
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from slot_bridge_v3 import (  # noqa: E402
    Frame,
    MAX_BODY,
    ProtocolError,
    ReferenceStage,
    validate_main_slot_envelope,
)

from amplifi_firmware import refresh_checksums  # noqa: E402


class SlotBridgeV3Tests(unittest.TestCase):
    def test_frame_round_trip_is_one_ep0_packet(self) -> None:
        frame = Frame(5, 0x12345678, bytes(range(MAX_BODY)))
        wire = frame.encode()
        self.assertEqual(len(wire), 64)
        self.assertEqual(Frame.decode(wire), frame)

    def test_frame_rejects_every_sampled_corruption(self) -> None:
        for mutation in [0, 7, 19, 20, 63]:
            with self.subTest(mutation=mutation):
                wire = bytearray(Frame(5, 9, bytes(range(MAX_BODY))).encode())
                wire[mutation] ^= 0x80
                with self.assertRaises(ProtocolError):
                    Frame.decode(bytes(wire))

    def test_stage_requires_source_hash_sequential_complete_data_and_challenge(self) -> None:
        original = b"stock-slot"
        replacement = bytes(range(97))
        stage = ReferenceStage(original)
        stage.begin(hashlib.sha256(original).digest(), len(replacement))
        stage.set_expected_hash(hashlib.sha256(replacement).digest())
        for offset in range(0, len(replacement), 40):
            stage.write(offset, replacement[offset : offset + 40])
        self.assertEqual(stage.verify(), hashlib.sha256(replacement).digest())
        challenge = stage.issue_challenge(b"0123456789abcdef")
        self.assertEqual(stage.commit(challenge), replacement)

    def test_stage_rejects_wrong_source_hash_before_accepting_data(self) -> None:
        with self.assertRaisesRegex(ProtocolError, "source hash"):
            ReferenceStage(b"stock").begin(bytes(32), 10)

    def test_stage_rejects_out_of_order_or_oversized_chunk(self) -> None:
        stage = ReferenceStage(b"stock")
        stage.begin(hashlib.sha256(b"stock").digest(), 41)
        stage.set_expected_hash(hashlib.sha256(b"x" * 41).digest())
        with self.assertRaisesRegex(ProtocolError, "sequential"):
            stage.write(1, b"x")
        with self.assertRaisesRegex(ProtocolError, "wire bound"):
            stage.write(0, b"x" * 41)

    def test_disconnect_style_abort_invalidates_verified_commit(self) -> None:
        stage = ReferenceStage(b"a")
        stage.begin(hashlib.sha256(b"a").digest(), 1)
        stage.set_expected_hash(hashlib.sha256(b"b").digest())
        stage.write(0, b"b")
        stage.verify()
        challenge = stage.issue_challenge(b"0123456789abcdef")
        stage.abort()
        with self.assertRaisesRegex(ProtocolError, "challenge"):
            stage.commit(challenge)

    def test_main_slot_envelope_requires_both_integrity_layers(self) -> None:
        root = Path(__file__).resolve().parents[1]
        payload = (
            root / "evidence/derived/versions/2.61.00/l6ia/image-00-decoded.bin"
        ).read_bytes()
        import struct
        import zlib

        header = struct.pack(
            "<4I",
            0x56112603,
            0x02610000,
            zlib.crc32(payload) & 0xFFFFFFFF,
            len(payload),
        ) + bytes(0x1F0)
        envelope = header + payload
        self.assertEqual(validate_main_slot_envelope(envelope), payload)

        bad_outer = bytearray(envelope)
        bad_outer[0x210] ^= 1
        with self.assertRaisesRegex(ProtocolError, "outer slot payload CRC"):
            validate_main_slot_envelope(bytes(bad_outer))

        bad_inner_payload = bytearray(payload)
        bad_inner_payload[0x80] ^= 1
        bad_inner_payload = bytearray(refresh_checksums(bytes(bad_inner_payload)))
        # Corrupt only the inner CRC after refreshing the outer CRC below.
        bad_inner_payload[8] ^= 1
        bad_inner = (
            struct.pack(
                "<4I",
                0x56112603,
                0x02610000,
                zlib.crc32(bad_inner_payload) & 0xFFFFFFFF,
                len(bad_inner_payload),
            )
            + bytes(0x1F0)
            + bad_inner_payload
        )
        with self.assertRaisesRegex(ProtocolError, "inner MainCode"):
            validate_main_slot_envelope(bytes(bad_inner))


if __name__ == "__main__":
    unittest.main()
