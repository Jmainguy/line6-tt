import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot  # noqa: E402
from phase3_companion_sd_slots import (  # noqa: E402
    CANDIDATE_HASHES, CANDIDATE_TMF, CANDIDATE_TMF_SHA256,
    STOCK_HASHES, STOCK_TMF, STOCK_TMF_SHA256, load_images, patch_slots,
)


class CompanionSlotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = load_images(STOCK_TMF, STOCK_TMF_SHA256, STOCK_HASHES)
        cls.candidate = load_images(CANDIDATE_TMF, CANDIDATE_TMF_SHA256, CANDIDATE_HASHES)

    def card(self):
        card = tempfile.TemporaryFile()
        card.truncate(SLOT_OFFSETS[3] + 0x200 + len(self.stock[3]) + 4096)
        for image_id in (0, 2, 3):
            write_slot(card.fileno(), image_id, SLOT_OFFSETS[image_id], 0,
                       PINNED_FIRMWARE_VERSION, self.stock[image_id])
        return card

    def test_install_then_exact_rollback(self):
        with self.card() as card:
            installed = patch_slots(card.fileno(), STOCK_HASHES, self.candidate)
            self.assertEqual({x["image_id"] for x in installed}, {0, 2, 3})
            rolled = patch_slots(card.fileno(), CANDIDATE_HASHES, self.stock)
            self.assertEqual({x["payload_sha256"] for x in rolled}, set(STOCK_HASHES.values()))
            for image_id in (0, 2, 3):
                _, payload = read_slot(card.fileno(), image_id, SLOT_OFFSETS[image_id])
                self.assertEqual(payload, self.stock[image_id])

    def test_preflight_refuses_any_mismatched_slot_before_writes(self):
        with self.card() as card:
            wrong = dict(STOCK_HASHES); wrong[3] = "00" * 32
            with self.assertRaisesRegex(RuntimeError, "slot 3 preflight mismatch"):
                patch_slots(card.fileno(), wrong, self.candidate)
            for image_id in (0, 2, 3):
                _, payload = read_slot(card.fileno(), image_id, SLOT_OFFSETS[image_id])
                self.assertEqual(payload, self.stock[image_id])


if __name__ == "__main__":
    unittest.main()
