from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from tools.phase10_lpc_rate_path import analyze


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/firmware/image-00-arm.bin"
MANUAL = ROOT / "evidence/reference/nxp/UM10430.txt"


class LpcRatePathTests(unittest.TestCase):
    def test_exact_initializer_is_external_clock_slave(self):
        report = analyze(IMAGE.read_bytes(), MANUAL.read_bytes())
        contract = report["decoded_contract"]
        self.assertTrue(contract["tx_slave"] and contract["rx_slave"])
        self.assertTrue(contract["tx_uses_rx_clock"])
        self.assertFalse(contract["lpc_generates_mclk_or_bit_clock"])
        self.assertEqual(contract["serial_clocks_per_frame"], 64)
        self.assertEqual(report["register_values"]["TXRATE"], 0)
        self.assertEqual(report["register_values"]["RXRATE"], 0)

    def test_changed_image_and_manual_fail_closed(self):
        image = bytearray(IMAGE.read_bytes())
        image[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "exact stock"):
            analyze(bytes(image), MANUAL.read_bytes())
        manual = bytearray(MANUAL.read_bytes())
        manual[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "UM10430"):
            analyze(IMAGE.read_bytes(), bytes(manual))


if __name__ == "__main__":
    unittest.main()
