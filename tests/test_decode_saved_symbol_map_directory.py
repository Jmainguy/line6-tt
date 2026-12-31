import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from decode_saved_symbol_map import (
    OBJECT_OFFSET,
    OBJECT_SIZE,
    resolve_object_offset,
)


class SavedSymbolMapDirectoryTests(unittest.TestCase):
    def test_accepts_bank_a_and_bank_b_displacements(self):
        self.assertEqual(
            resolve_object_offset(struct.pack("<II", 2, OBJECT_SIZE)),
            OBJECT_OFFSET,
        )
        self.assertEqual(
            resolve_object_offset(struct.pack("<II", 0x1000, OBJECT_SIZE)),
            0x09200200,
        )

    def test_rejects_unexpected_displacement_or_length(self):
        for entry in (
            struct.pack("<II", 0, OBJECT_SIZE),
            struct.pack("<II", 3, OBJECT_SIZE),
            struct.pack("<II", 0x2000, OBJECT_SIZE),
            struct.pack("<II", 2, OBJECT_SIZE - 4),
            b"\x00\x00\x00\x00",
        ):
            with self.subTest(entry=entry.hex()):
                with self.assertRaises(ValueError):
                    resolve_object_offset(entry)
