from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from ssp_message_routing import decode_header, select_route


class SspMessageRoutingTests(unittest.TestCase):
    def test_all_destinations_with_recovered_boot_routes(self):
        # Static boot registration model only, not a live route-table dump.
        routes = [(0, 0xffff, 1), (0x100, 0xff, 2), (0x300, 0xff, 3)]
        for destination in range(65536):
            expected = 2 if destination >> 8 == 1 else 3 if destination >> 8 == 3 else 1
            self.assertEqual(select_route(destination, routes), expected)

    def test_ssp_route_boundaries_and_exact_override(self):
        routes = [(0, 0xffff, 1), (0x100, 0xff, 2), (0x123, 0, 3)]
        for destination, expected in [(0xff, 1), (0x100, 2), (0x123, 3), (0x1ff, 2), (0x200, 1)]:
            self.assertEqual(select_route(destination, routes), expected)
        self.assertIsNone(select_route(0x200, [(0x100, 0xff, 2)]))

    def test_first_equal_mask_wins(self):
        self.assertEqual(select_route(0x123, [(0x100, 0xff, 2), (0x100, 0xff, 3)]), 2)

    def test_header_bitfields_and_alignment(self):
        header = decode_header(struct.pack("<II", (2 << 28) | (3 << 26) | 5, (0x123 << 16) | 7))
        self.assertEqual((header.message_type, header.flags, header.payload_length), (2, 3, 5))
        self.assertEqual((header.word1_low, header.destination, header.padded_length), (7, 0x123, 16))
        with self.assertRaises(ValueError):
            decode_header(bytes(7))
