import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from phase10_96khz_cadence_contract import build  # noqa: E402


class CadenceContractTest(unittest.TestCase):
    def test_static_path_needs_no_dma_or_format_patch(self):
        result = build(ROOT / "evidence/derived/firmware/image-00-arm.bin",
                       ROOT / "evidence/derived/l6ia/image-04-decoded.bin")
        self.assertEqual(result["rate_hz"], 96000)
        self.assertEqual(result["lpc_i2s"]["dma1"], 0)
        self.assertEqual(result["lpc_i2s"]["dma2"], 0)
        self.assertFalse(result["lpc_i2s"]["fixed_divider_or_dma_count_rewrite"])
        self.assertFalse(result["sharc_sport"]["format_or_divider_rewrite"])
        self.assertTrue(result["static_rewrite_complete"])
        self.assertFalse(result["live_capacity_proven"])


if __name__ == "__main__":
    unittest.main()
