from pathlib import Path
import unittest

from tools.phase10_lpc_usb_buffer_placement import analyze

ROOT = Path(__file__).resolve().parents[1]
STOCK = ROOT / "evidence/derived/l6ia/image-00-decoded.bin"


class LpcUsbBufferPlacementTests(unittest.TestCase):
    def test_both_requested_rates_fit_bounded_gaps(self):
        report = analyze(STOCK.read_bytes())
        self.assertEqual(report["implementation_order"], [96_000, 192_000])
        for pool in report["candidate_modes"]["96000"]["pools"]:
            self.assertEqual(pool["bytes"], 416)
            self.assertEqual(pool["tail_guard_bytes"], 480)
        for pool in report["candidate_modes"]["192000"]["pools"]:
            self.assertEqual(pool["bytes"], 800)
            self.assertEqual(pool["tail_guard_bytes"], 96)
        self.assertTrue(report["static_fit_proven"])
        self.assertFalse(report["runtime_ownership_proven"])
        self.assertFalse(report["placement_authorized"])

    def test_wrong_image_fails_closed(self):
        damaged = bytearray(STOCK.read_bytes())
        damaged[-1] ^= 1
        with self.assertRaises(ValueError):
            analyze(bytes(damaged))


if __name__ == "__main__":
    unittest.main()
