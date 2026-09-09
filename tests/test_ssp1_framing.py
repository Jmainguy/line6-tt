from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from analyze_ssp1_framing import analyze


class Ssp1FramingTests(unittest.TestCase):
    def test_exact_stock_literals(self):
        image = (ROOT / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes()
        literals = analyze(image)["literals"]
        self.assertEqual(literals["rx_callback_thumb"]["value"], "0x100112f5")
        self.assertEqual(literals["tx_callback_thumb"]["value"], "0x10011701")
        for direction in ("rx", "tx", "initial"):
            self.assertEqual(literals[f"{direction}_header"]["value"], "0xfacef00d")
            self.assertEqual(literals[f"{direction}_trailer"]["value"], "0xd00fecaf")
        self.assertEqual(literals["rx_alternative_marker"]["value"], "0xdeadbeef")

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError):
            analyze(bytes(128))
