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
    "patch_custom_card_slot0", ROOT / "tools" / "patch_custom_card_slot0.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PatchCustomCardSlot0Tests(unittest.TestCase):
    def make_card(self, path: Path, payload: bytes) -> None:
        offset = MODULE.SLOT_OFFSETS[0]
        with path.open("wb") as stream:
            stream.truncate(offset + MODULE.SLOT_PAYLOAD_OFFSET + len(payload) + 4096)
        fd = os.open(path, os.O_RDWR)
        try:
            header = struct.pack(
                "<4I",
                0x56112603,
                MODULE.PINNED_FIRMWARE_VERSION,
                zlib.crc32(payload) & 0xFFFFFFFF,
                len(payload),
            )
            os.pwrite(fd, header, offset)
            os.pwrite(fd, bytes(MODULE.SLOT_PAYLOAD_OFFSET - 16), offset + 16)
            os.pwrite(fd, payload, offset + MODULE.SLOT_PAYLOAD_OFFSET)
        finally:
            os.close(fd)

    def test_patch_is_confined_to_slot_zero_and_verified(self) -> None:
        current = b"current-maincode"
        desired = b"desired-maincode"
        original_hash = MODULE.EXPECTED_CURRENT_V1_SHA256
        desired_hash = MODULE.EXPECTED_V2_SHA256
        MODULE.EXPECTED_CURRENT_V1_SHA256 = MODULE.sha256(current)
        MODULE.EXPECTED_V2_SHA256 = MODULE.sha256(desired)
        try:
            with tempfile.TemporaryDirectory() as directory:
                card = Path(directory) / "card.img"
                self.make_card(card, current)
                sentinel_offset = MODULE.SLOT_OFFSETS[0] - 32
                with card.open("r+b") as stream:
                    stream.seek(sentinel_offset)
                    stream.write(bytes(range(32)))
                    stream.seek(MODULE.SLOT_OFFSETS[0] + MODULE.SLOT_PAYLOAD_OFFSET + len(current))
                    tail_before = stream.read(64)
                result = MODULE.patch_and_verify(card, desired)
                with card.open("rb") as stream:
                    stream.seek(sentinel_offset)
                    self.assertEqual(stream.read(32), bytes(range(32)))
                    stream.seek(MODULE.SLOT_OFFSETS[0] + MODULE.SLOT_PAYLOAD_OFFSET + len(desired))
                    self.assertEqual(stream.read(64), tail_before)
                self.assertEqual(result["payload_sha256"], MODULE.sha256(desired))
        finally:
            MODULE.EXPECTED_CURRENT_V1_SHA256 = original_hash
            MODULE.EXPECTED_V2_SHA256 = desired_hash

    def test_rejects_unexpected_current_slot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            card = Path(directory) / "card.img"
            self.make_card(card, b"wrong")
            with self.assertRaisesRegex(RuntimeError, "not the fully verified v1"):
                MODULE.patch_and_verify(card, b"desired")


if __name__ == "__main__":
    unittest.main()
