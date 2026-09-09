import unittest

from tools.phase3_protocol import decode_response, setup_packet


VECTORS = {
    "ping": "54544d31010100002a00040050494e47955d9243",
    "capabilities": "54544d310102000003000c007f00000040003000420e0000a4d7b2be",
    "secondary": "54544d310105000096043000202122232425262728292a2b2c2d2e2f303132333435363738393a3b5a5b58595e5f5c5d52535051565754554a4b484951d8442d",
    "final": "54544d3101050000410e1000aeafacada2a3a0a1a6a7a4a55a5b5859135dff93",
    "range": "54544d3101050500420e00000d521d2b",
    "unknown": "54544d3101ff030009000000b126c17b",
}


class Phase3ProtocolTests(unittest.TestCase):
    def test_setup_packet(self):
        self.assertEqual(setup_packet(5, 0x1234).hex(), "c069050034124000")

    def test_firmware_generated_vectors_decode(self):
        decoded = {name: decode_response(bytes.fromhex(value)) for name, value in VECTORS.items()}
        self.assertEqual(decoded["ping"].body, b"PING")
        self.assertEqual(decoded["capabilities"].sequence, 3)
        self.assertEqual(len(decoded["secondary"].body), 48)
        self.assertEqual(len(decoded["final"].body), 16)
        self.assertEqual(decoded["range"].status, 5)
        self.assertEqual(decoded["unknown"].status, 3)

    def test_every_byte_corruption_is_rejected_when_it_affects_structure_or_crc(self):
        packet = bytearray.fromhex(VECTORS["secondary"])
        for index in range(len(packet)):
            corrupted = packet.copy()
            corrupted[index] ^= 0x80
            with self.assertRaises(ValueError):
                decode_response(bytes(corrupted))

    def test_truncation_extension_and_invalid_setup_bounds(self):
        packet = bytes.fromhex(VECTORS["ping"])
        for length in range(len(packet)):
            with self.assertRaises(ValueError):
                decode_response(packet[:length])
        with self.assertRaises(ValueError):
            decode_response(packet + b"\0")
        for kwargs in ({"command": -1}, {"command": 0x10000},
                       {"command": 1, "sequence": 0x10000},
                       {"command": 1, "length": 65}):
            with self.assertRaises(ValueError):
                setup_packet(**kwargs)


if __name__ == "__main__":
    unittest.main()
