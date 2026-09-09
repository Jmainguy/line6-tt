import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).parents[1] / "tools" / "windows_interposer_control_reference.py"
SPEC = importlib.util.spec_from_file_location("windows_interposer_control_reference", SCRIPT)
REFERENCE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(REFERENCE)


class WindowsInterposerControlReferenceTests(unittest.TestCase):
    def test_begin_packet_decodes_to_direct_rust_transfer(self):
        payload = bytes.fromhex("aa000006")
        setup = REFERENCE.setup_packet(0x40, 0x68, 0, 0, len(payload))
        envelope = REFERENCE.encode_out(setup, payload)
        self.assertEqual(
            envelope.hex(),
            "1800000007020000000000004068000000000400aa000006",
        )
        self.assertEqual(REFERENCE.decode_out(envelope), (setup, payload))

    def test_full_64_byte_packet_fills_windows_buffer(self):
        payload = bytes(range(64))
        setup = REFERENCE.setup_packet(0x40, 0x68, 0, 0, len(payload))
        envelope = REFERENCE.encode_out(setup, payload)
        self.assertEqual(len(envelope), REFERENCE.WINDOWS_BUFFER_BYTES)
        self.assertEqual(REFERENCE.decode_out(envelope), (setup, payload))

    def test_in_request_contains_only_setup(self):
        setup = REFERENCE.setup_packet(0xC0, 0x68, 0, 0, 4)
        self.assertEqual(
            REFERENCE.encode_in_request(setup).hex(),
            "140000000702000000000000c068000000000400",
        )

    def test_rejects_oversized_packet(self):
        payload = bytes(65)
        setup = REFERENCE.setup_packet(0x40, 0x68, 0, 0, len(payload))
        with self.assertRaises(ValueError):
            REFERENCE.encode_out(setup, payload)


if __name__ == "__main__":
    unittest.main()
