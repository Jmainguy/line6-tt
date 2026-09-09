from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from tools.sharc_sru2_inventory import STOCK_SHA256, inventory


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"


class SharcSru2InventoryTests(unittest.TestCase):
    def test_stock_inventory_recognizes_only_dpi13_clear(self):
        report = inventory(IMAGE.read_bytes())
        self.assertEqual(report["image_sha256"], STOCK_SHA256)
        self.assertEqual(len(report["direct_accesses"]), 2)
        self.assertEqual(report["exact_address_constructors"], [])
        self.assertEqual(
            {entry["register_name"] for entry in report["direct_accesses"]},
            {"SRU2_PIN2"},
        )
        self.assertEqual(report["recognized_rmw"]["cleared_bits"], list(range(12, 18)))
        self.assertEqual(report["recognized_rmw"]["field"], "DPI13 output-source selector")

    def test_nonstock_image_is_rejected(self):
        changed = bytearray(IMAGE.read_bytes())
        changed[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "exact stock"):
            inventory(bytes(changed))


if __name__ == "__main__":
    unittest.main()
