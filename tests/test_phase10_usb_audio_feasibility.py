import unittest

from tools.phase10_usb_audio_feasibility import analyze, packet_bytes


class UsbAudioFeasibilityTests(unittest.TestCase):
    def test_stock_and_target_packet_ceilings(self):
        self.assertEqual(packet_bytes(48_000, 2), 56)
        self.assertEqual(packet_bytes(96_000, 2), 104)
        self.assertEqual(packet_bytes(192_000, 2), 200)

    def test_target_clock_ratios_are_exact(self):
        report = analyze()
        self.assertEqual(report["implementation_order"], [96_000, 192_000])
        self.assertEqual(
            [(case["rate"], case["channels"]) for case in report["cases"]],
            [(96_000, 2), (192_000, 2)],
        )
        self.assertEqual(
            report["explicitly_out_of_scope_rates"],
            [32_000, 44_100, 64_000, 88_200, 176_400],
        )
        self.assertEqual(
            report["hardware_supported_targets"],
            [
                {"rate": 96_000, "mclk": 24_576_000, "mclk_lrck_ratio": 256},
                {"rate": 192_000, "mclk": 24_576_000, "mclk_lrck_ratio": 128},
            ],
        )
        for target in report["hardware_supported_targets"]:
            self.assertEqual(target["rate"] * target["mclk_lrck_ratio"],
                             target["mclk"])

    def test_invalid_dimensions_fail_closed(self):
        for arguments in ((0, 2), (96_000, 0), (-1, 2)):
            with self.assertRaises(ValueError):
                packet_bytes(*arguments)


if __name__ == "__main__":
    unittest.main()
