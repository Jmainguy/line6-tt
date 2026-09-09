from __future__ import annotations

import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "build_stock_card_image", ROOT / "tools" / "build_stock_card_image.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class StockCardSlotTests(unittest.TestCase):
    def make_slot(self, path: Path, payload: bytes, *, crc_delta: int = 0) -> None:
        crc = (zlib.crc32(payload) + crc_delta) & 0xFFFFFFFF
        with path.open("wb") as stream:
            stream.write(struct.pack("<4I", MODULE.SLOT_MAGIC, 0x02600000, crc, len(payload)))
            stream.write(bytes(MODULE.SLOT_PAYLOAD_OFFSET - 16))
            stream.write(payload)

    def test_read_and_write_slot_round_trip_and_clear_tail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "slot.bin"
            old = bytes(range(64)) * 8
            new = b"stock" * 37
            self.make_slot(path, old)
            fd = __import__("os").open(path, __import__("os").O_RDWR)
            try:
                version, payload = MODULE.read_slot(fd, 0, 0)
                self.assertEqual(version, 0x02600000)
                self.assertEqual(payload, old)
                MODULE.write_slot(fd, 0, 0, len(old), 0x02610000, new)
                version, payload = MODULE.read_slot(fd, 0, 0)
                self.assertEqual(version, 0x02610000)
                self.assertEqual(payload, new)
                tail = __import__("os").pread(fd, len(old) - len(new), MODULE.SLOT_PAYLOAD_OFFSET + len(new))
                self.assertEqual(tail, bytes(len(tail)))
            finally:
                __import__("os").close(fd)

    def test_rejects_bad_crc(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "slot.bin"
            self.make_slot(path, b"payload", crc_delta=1)
            fd = __import__("os").open(path, __import__("os").O_RDONLY)
            try:
                with self.assertRaisesRegex(ValueError, "CRC mismatch"):
                    MODULE.read_slot(fd, 0, 0)
            finally:
                __import__("os").close(fd)

    def test_rejects_nonzero_reserved_area(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "slot.bin"
            self.make_slot(path, b"payload")
            with path.open("r+b") as stream:
                stream.seek(16)
                stream.write(b"x")
            fd = __import__("os").open(path, __import__("os").O_RDONLY)
            try:
                with self.assertRaisesRegex(ValueError, "reserved area"):
                    MODULE.read_slot(fd, 0, 0)
            finally:
                __import__("os").close(fd)

    def test_verifies_every_byte_outside_allowed_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            output = Path(directory) / "output.bin"
            original = bytes(range(256)) * 32
            source.write_bytes(original)
            changed = bytearray(original)
            changed[100:120] = bytes(20)
            output.write_bytes(changed)
            checked = MODULE.verify_equal_outside_ranges(source, output, [(100, 120)])
            self.assertEqual(checked, len(original) - 20)
            changed[4096] ^= 1
            output.write_bytes(changed)
            with self.assertRaisesRegex(ValueError, "unexpected mutation"):
                MODULE.verify_equal_outside_ranges(source, output, [(100, 120)])

    def test_rejects_overlapping_or_out_of_bounds_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            output = Path(directory) / "output.bin"
            source.write_bytes(bytes(32))
            output.write_bytes(bytes(32))
            with self.assertRaisesRegex(ValueError, "overlap"):
                MODULE.verify_equal_outside_ranges(source, output, [(4, 12), (11, 16)])
            with self.assertRaisesRegex(ValueError, "invalid allowed"):
                MODULE.verify_equal_outside_ranges(source, output, [(0, 33)])


if __name__ == "__main__":
    unittest.main()
