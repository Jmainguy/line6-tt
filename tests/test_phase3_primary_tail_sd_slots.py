from __future__ import annotations

import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_stock_card_image import PINNED_FIRMWARE_VERSION, SLOT_OFFSETS, read_slot, write_slot  # noqa: E402
from phase3_primary_tail_sd_slots import patch_slots, sha256  # noqa: E402


class PrimaryTailSlotTests(unittest.TestCase):
    def test_install_order_result_and_rollback(self) -> None:
        old = {0: b"old-zero" * 31, 2: b"old-two" * 29, 3: b"old-three" * 23}
        new = {0: b"new-zero" * 37, 2: b"new-two" * 41, 3: b"new-three" * 43}
        expected = {image_id: sha256(data) for image_id, data in old.items()}
        with tempfile.NamedTemporaryFile() as temp:
            temp.truncate(SLOT_OFFSETS[3] + 2 * 1024 * 1024)
            fd = os.open(temp.name, os.O_RDWR)
            try:
                for image_id in (0, 2, 3):
                    write_slot(fd, image_id, SLOT_OFFSETS[image_id], len(old[image_id]),
                               PINNED_FIRMWARE_VERSION, old[image_id])
                result = patch_slots(fd, expected, new)
                self.assertEqual([item["image_id"] for item in result], [0, 2, 3])
                for image_id in (0, 2, 3):
                    self.assertEqual(read_slot(fd, image_id, SLOT_OFFSETS[image_id])[1], new[image_id])
                patch_slots(fd, {i: sha256(new[i]) for i in new}, old)
                for image_id in (0, 2, 3):
                    self.assertEqual(read_slot(fd, image_id, SLOT_OFFSETS[image_id])[1], old[image_id])
            finally:
                os.close(fd)

    def test_mismatch_refuses_before_any_write(self) -> None:
        old = {0: b"zero", 2: b"two", 3: b"three"}
        with tempfile.NamedTemporaryFile() as temp:
            temp.truncate(SLOT_OFFSETS[3] + 2 * 1024 * 1024)
            fd = os.open(temp.name, os.O_RDWR)
            try:
                for image_id in (0, 2, 3):
                    write_slot(fd, image_id, SLOT_OFFSETS[image_id], len(old[image_id]),
                               PINNED_FIRMWARE_VERSION, old[image_id])
                expected = {i: sha256(old[i]) for i in old}
                expected[2] = hashlib.sha256(b"wrong").hexdigest()
                with self.assertRaisesRegex(RuntimeError, "slot 2 preflight mismatch"):
                    patch_slots(fd, expected, {i: b"new" for i in old})
                for image_id in (0, 2, 3):
                    self.assertEqual(read_slot(fd, image_id, SLOT_OFFSETS[image_id])[1], old[image_id])
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
