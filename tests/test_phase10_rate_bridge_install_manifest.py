import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from phase10_rate_bridge_install_manifest import build  # noqa: E402


class RateBridgeInstallManifestTest(unittest.TestCase):
    def setUp(self):
        self.data = build(
            ROOT / "evidence/source/schematics/line6-amplifi-tt-p31-1-main-rev-a.pdf",
            ROOT / "evidence/source/datasheets/TCA9536.pdf",
        )

    def test_only_96_then_192_are_targets(self):
        self.assertEqual(self.data["target_order"], [96000, 192000])
        self.assertIn(64000, self.data["excluded_rates"])

    def test_exact_address_package_and_pinout(self):
        part = self.data["part"]
        self.assertEqual(part["address_7bit"], "0x41")
        self.assertEqual(part["package"], "8-pin VSSOP (DGK)")
        self.assertEqual(part["pins"]["SCL"], 6)
        self.assertEqual(part["pins"]["SDA"], 7)

    def test_fail_closed_before_alternate_rate(self):
        self.assertFalse(self.data["authorized"])
        self.assertFalse(self.data["alternate_rate_flash_authorized"])
        self.assertEqual(self.data["first_power_acceptance"]["firmware"],
                         "unchanged known-good 48-kHz firmware only")
        self.assertIn("command state 00 only while CODEC_RESET is asserted",
                      self.data["commanded_48_acceptance"])


if __name__ == "__main__":
    unittest.main()
