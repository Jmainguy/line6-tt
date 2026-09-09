import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from firmware_catalog_symbols import extract


class CatalogSymbolsTests(unittest.TestCase):
    def test_exact_firmware_symbols(self):
        raw, table = extract((ROOT / "evidence/derived/l6ia/image-05-decoded.bin").read_bytes())
        self.assertEqual(len(table.symbols), 944)
        self.assertEqual(len(raw), 0x5bc5)
        for i, name in [(0x254, "GuitarProc"), (0x13e, "Gate"),
                        (0x23c, "WahEnable"), (0x262, "GuitOutputGain")]:
            self.assertEqual(table.by_id(i).name, name)

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError):
            extract(bytes(512))
