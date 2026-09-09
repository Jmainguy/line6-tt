import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot  # noqa: E402
from phase3_sd_slot import (  # noqa: E402
    PHASE3_IMAGE_SHA256,
    PHASE3_TMF,
    PHASE3_TMF_SHA256,
    STOCK_IMAGE_SHA256,
    STOCK_TMF,
    STOCK_TMF_SHA256,
    image0,
    patch_slot,
)


class Phase3SdSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = image0(STOCK_TMF, STOCK_TMF_SHA256, STOCK_IMAGE_SHA256)
        cls.phase3 = image0(PHASE3_TMF, PHASE3_TMF_SHA256, PHASE3_IMAGE_SHA256)

    def test_exact_install_and_rollback_with_size_change(self):
        with tempfile.TemporaryFile() as card:
            card.truncate(SLOT_OFFSETS[0] + 0x200 + len(self.phase3) + 4096)
            write_slot(card.fileno(), 0, SLOT_OFFSETS[0], 0, PINNED_FIRMWARE_VERSION, self.stock)
            installed = patch_slot(card.fileno(), STOCK_IMAGE_SHA256, self.phase3)
            self.assertEqual(installed["payload_sha256"], PHASE3_IMAGE_SHA256)
            rolled_back = patch_slot(card.fileno(), PHASE3_IMAGE_SHA256, self.stock)
            self.assertEqual(rolled_back["payload_sha256"], STOCK_IMAGE_SHA256)
            version, payload = read_slot(card.fileno(), 0, SLOT_OFFSETS[0])
            self.assertEqual(version, PINNED_FIRMWARE_VERSION)
            self.assertEqual(payload, self.stock)

    def test_refuses_unexpected_current_payload_without_writing(self):
        with tempfile.TemporaryFile() as card:
            card.truncate(SLOT_OFFSETS[0] + 0x200 + len(self.stock) + 4096)
            write_slot(card.fileno(), 0, SLOT_OFFSETS[0], 0, PINNED_FIRMWARE_VERSION, self.stock)
            with self.assertRaisesRegex(RuntimeError, "not the confirmed source"):
                patch_slot(card.fileno(), PHASE3_IMAGE_SHA256, self.phase3)
            _, payload = read_slot(card.fileno(), 0, SLOT_OFFSETS[0])
            self.assertEqual(payload, self.stock)


if __name__ == "__main__":
    unittest.main()
