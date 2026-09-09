import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from phase10_converter_rate_manifest import build  # noqa: E402


class ConverterRateManifestTest(unittest.TestCase):
    def test_only_native_96_then_192_targets(self):
        result = build(
            ROOT / "evidence/derived/l6ia/image-04-decoded.bin",
            ROOT / "evidence/source/datasheets/CS4272_F1.pdf",
            ROOT / "evidence/source/datasheets/CS4392_F1.pdf",
        )
        self.assertEqual(result["priority"], [96000, 192000])
        self.assertEqual(result["rates"]["96000"]["mclk_ratio"], 256)
        self.assertEqual(result["rates"]["192000"]["mclk_ratio"], 128)
        self.assertEqual(result["rates"]["96000"]["CS4272"]["standalone_M1_M0"], "10")
        self.assertEqual(result["rates"]["96000"]["CS4392"]["control_reg01_mask_03"], "01")
        self.assertEqual(result["board_wiring"]["converter_mode"], "standalone I2S slave")
        self.assertEqual(result["board_wiring"]["CS4272"]["M1_M0"], "00")
        self.assertEqual(result["board_wiring"]["CS4392"]["M3_M2_M1_M0"], "0000")
        self.assertFalse(result["board_wiring"]["firmware_only_dynamic_rate_switch"])
        self.assertFalse(result["mutation_authorized"])


if __name__ == "__main__":
    unittest.main()
