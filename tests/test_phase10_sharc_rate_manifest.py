from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from tools.phase10_sharc_rate_manifest import IMAGE_SHA256, manifest, pcg_values


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"


class SharcRateManifestTests(unittest.TestCase):
    def test_stock_registers_are_rederived_exactly(self):
        report = manifest(IMAGE.read_bytes())
        self.assertEqual(report["image_sha256"], IMAGE_SHA256)
        stock = report["modes"]["48000"]
        self.assertEqual(stock["pcg_ctla0"], 0xC0000200)
        self.assertEqual(stock["pcg_ctla1"], 0xC0400008)
        self.assertEqual(stock["pcg_pw1"], 0x01000100)

    def test_96_and_192_are_integral_and_keep_64_bit_clocks(self):
        expected = {
            96_000: (0xC0000100, 0xC0200004, 0x01000080),
            192_000: (0xC0000080, 0xC0100002, 0x01000040),
        }
        for rate, values in expected.items():
            mode = pcg_values(rate)
            self.assertEqual(
                (mode["pcg_ctla0"], mode["pcg_ctla1"], mode["pcg_pw1"]), values
            )
            self.assertEqual(24_576_000 // mode["serial_clock_divisor"], rate * 64)

    def test_unsupported_rate_and_nonstock_image_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "rate must"):
            pcg_values(44_100)
        changed = bytearray(IMAGE.read_bytes())
        changed[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "exact stock"):
            manifest(bytes(changed))


if __name__ == "__main__":
    unittest.main()
