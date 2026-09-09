from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "build_custom_card_image", ROOT / "tools" / "build_custom_card_image.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class CustomCardImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.stock_tmf = (ROOT / "evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").read_bytes()
        cls.custom_tmf = (
            ROOT
            / "evidence/derived/custom-firmware/ToneMatchDesktop_v2_61_00_usb_read.tmf"
        ).read_bytes()

    def test_pinned_custom_archive_changes_only_image_zero(self) -> None:
        stock_data = MODULE.decoded_archive(self.stock_tmf)
        custom_data = MODULE.decoded_archive(self.custom_tmf)
        stock, custom = MODULE.validate_custom_archive(stock_data, custom_data)
        self.assertEqual(stock.image_count, 10)
        self.assertEqual(custom.image_count, 10)
        self.assertNotEqual(stock.images[0].decoded_sha256, custom.images[0].decoded_sha256)
        self.assertEqual(
            [image.decoded_sha256 for image in stock.images[1:]],
            [image.decoded_sha256 for image in custom.images[1:]],
        )

    def test_rejects_stock_as_custom(self) -> None:
        stock_data = MODULE.decoded_archive(self.stock_tmf)
        with self.assertRaisesRegex(ValueError, "byte-identical"):
            MODULE.validate_custom_archive(stock_data, stock_data)


if __name__ == "__main__":
    unittest.main()
