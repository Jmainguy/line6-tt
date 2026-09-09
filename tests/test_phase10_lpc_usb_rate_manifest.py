from pathlib import Path
import unittest

from tools.phase10_lpc_usb_rate_manifest import analyze


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/firmware/image-00-arm.bin"


class LpcUsbRateManifestTests(unittest.TestCase):
    def test_exact_stock_and_requested_targets(self):
        report = analyze(IMAGE.read_bytes())
        self.assertEqual(report["implementation_order"], [96_000, 192_000])
        self.assertEqual(report["modes"]["96000"]["packet_length_choices"], [88, 96, 104])
        self.assertEqual(report["modes"]["192000"]["packet_length_choices"], [184, 192, 200])
        self.assertEqual(report["modes"]["96000"]["minimum_ring_words_per_direction"], 168)
        self.assertEqual(report["modes"]["96000"]["preserved_duration_ring_words_per_direction"], 336)
        self.assertEqual(report["modes"]["192000"]["preserved_duration_ring_words_per_direction"], 672)
        self.assertEqual(report["minimum_extra_storage_bytes"], {"96000": 384, "192000": 1_152})
        self.assertEqual(report["preserved_duration_extra_storage_bytes"],
                         {"96000": 1_728, "192000": 5_184})
        self.assertFalse(report["partial_patch_authorized"])
        self.assertTrue(report["placement_addresses_resolved"])
        self.assertTrue(report["minimum_96000_pool_live_sentinel_passed"])
        self.assertTrue(report["exact_96000_lpc_rewrite_sites_resolved"])

    def test_nonstock_image_is_rejected(self):
        damaged = bytearray(IMAGE.read_bytes())
        damaged[0x2D84] ^= 1
        with self.assertRaises(ValueError):
            analyze(bytes(damaged))


if __name__ == "__main__":
    unittest.main()
