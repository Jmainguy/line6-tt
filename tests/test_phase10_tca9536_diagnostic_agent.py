import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "c30e2fd80d6ee7a29f54f5371619260e92dcc809739226b675c4d4f96dd4bfbf"


class Tca9536DiagnosticAgentTest(unittest.TestCase):
    def test_deterministic_bounded_build(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            subprocess.run(["bash", ROOT / "tools/build_phase10_tca9536_diagnostic_agent.sh", first], check=True)
            subprocess.run(["bash", ROOT / "tools/build_phase10_tca9536_diagnostic_agent.sh", second], check=True)
            a = (Path(first) / "tca9536-diagnostic-agent.bin").read_bytes()
            b = (Path(second) / "tca9536-diagnostic-agent.bin").read_bytes()
            self.assertEqual(a, b)
            self.assertEqual(hashlib.sha256(a).hexdigest(), EXPECTED)
            self.assertLessEqual(len(a), 0x1C00)

    def test_read_only_device_register_scope(self):
        source = (ROOT / "firmware/phase10-tca9536-diagnostic-agent.c").read_text()
        self.assertIn("{0x00u, 0x01u, 0x03u, 0x50u}", source)
        self.assertIn("tt_lpc_i2c0_read_reg", source)
        self.assertNotIn("tt_lpc_i2c0_write_reg", source)
        self.assertIn("command==23u", source)
        self.assertNotIn("command==24u", source)
        self.assertIn("enter_critical", source)
        self.assertIn("leave_critical", source)


if __name__ == "__main__":
    unittest.main()
