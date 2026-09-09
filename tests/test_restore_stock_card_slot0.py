from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "restore_stock_card_slot0", ROOT / "tools" / "restore_stock_card_slot0.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class RestoreStockCardSlot0Tests(unittest.TestCase):
    def make_card(self, path: Path, payload: bytes) -> None:
        offset = MODULE.SLOT_OFFSETS[0]
        with path.open("wb") as stream:
            stream.truncate(offset + MODULE.SLOT_PAYLOAD_OFFSET + len(payload) + 64)
        fd = os.open(path, os.O_RDWR)
        try:
            os.pwrite(
                fd,
                struct.pack(
                    "<4I",
                    0x56112603,
                    MODULE.PINNED_FIRMWARE_VERSION,
                    zlib.crc32(payload) & 0xFFFFFFFF,
                    len(payload),
                ),
                offset,
            )
            os.pwrite(fd, bytes(MODULE.SLOT_PAYLOAD_OFFSET - 16), offset + 16)
            os.pwrite(fd, payload, offset + MODULE.SLOT_PAYLOAD_OFFSET)
        finally:
            os.close(fd)

    def test_restore_is_confined_and_verified(self) -> None:
        current = b"custom-maincode"
        stock = b"stock--maincode"
        original_current = MODULE.EXPECTED_CURRENT_V2_SHA256
        original_stock = MODULE.EXPECTED_STOCK_SHA256
        MODULE.EXPECTED_CURRENT_V2_SHA256 = MODULE.sha256(current)
        MODULE.EXPECTED_STOCK_SHA256 = MODULE.sha256(stock)
        try:
            with tempfile.TemporaryDirectory() as directory:
                card = Path(directory) / "card.img"
                self.make_card(card, current)
                sentinel_offset = MODULE.SLOT_OFFSETS[0] - 32
                with card.open("r+b") as stream:
                    stream.seek(sentinel_offset)
                    stream.write(bytes(range(32)))
                result = MODULE.restore_and_verify(card, stock)
                with card.open("rb") as stream:
                    stream.seek(sentinel_offset)
                    self.assertEqual(stream.read(32), bytes(range(32)))
                self.assertEqual(result["payload_sha256"], MODULE.sha256(stock))
        finally:
            MODULE.EXPECTED_CURRENT_V2_SHA256 = original_current
            MODULE.EXPECTED_STOCK_SHA256 = original_stock

    def test_rejects_unexpected_current_slot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            card = Path(directory) / "card.img"
            self.make_card(card, b"wrong")
            with self.assertRaisesRegex(RuntimeError, "not the exact v2"):
                MODULE.restore_and_verify(card, b"stock")


if __name__ == "__main__":
    unittest.main()
