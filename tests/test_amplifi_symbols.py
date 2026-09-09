import unittest
import zlib
from struct import pack

from tools.amplifi_symbols import SymbolTable


def fixture(*names: str) -> bytes:
    pool = bytearray()
    entries = bytearray()
    for name in names:
        raw = name.encode()
        entries += pack("<III", len(pool), zlib.crc32(raw), len(raw))
        pool += raw + b"\0"
    size = 8 + len(entries) + len(pool)
    return pack("<II", len(names), size) + entries + pool


class SymbolTableTests(unittest.TestCase):
    def test_parse_and_lookup(self):
        table = SymbolTable.parse(fixture("Amp", "Drive"))
        self.assertEqual(table.by_id(1).name, "Drive")
        self.assertEqual(table.by_name("Amp").symbol_id, 0)

    def test_bad_crc_is_rejected(self):
        data = bytearray(fixture("Amp"))
        data[-2] ^= 1
        with self.assertRaisesRegex(ValueError, "CRC32"):
            SymbolTable.parse(bytes(data))

    def test_bad_size_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "size"):
            SymbolTable.parse(fixture("Amp") + b"x")


if __name__ == "__main__":
    unittest.main()
