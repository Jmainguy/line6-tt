import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class I2cStatusAgentTest(unittest.TestCase):
    def test_deterministic_bounded_read_only_build(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            subprocess.run([ROOT / "tools/build_phase10_i2c_status_agent.sh", first], check=True)
            subprocess.run([ROOT / "tools/build_phase10_i2c_status_agent.sh", second], check=True)
            a = (Path(first) / "i2c-status-agent.bin").read_bytes()
            b = (Path(second) / "i2c-status-agent.bin").read_bytes()
            self.assertEqual(a, b)
            self.assertLessEqual(len(a), 0x1C00)
            self.assertEqual(
                hashlib.sha256(a).hexdigest(),
                "a8a39aa07ea367196353b859d353572ae5fc46780bae72b75a5c0b9488474895",
            )
            disassembly = (Path(first) / "disassembly.txt").read_text()
            self.assertIn("0x40086c84", disassembly)

    def test_mmio_pointers_are_const_read_only(self):
        source = (ROOT / "firmware/phase10-i2c-status-agent.c").read_text()
        self.assertIn("const volatile uint8_t *i2c", source)
        self.assertNotIn("volatile uint32_t *i2c", source)
        self.assertIn("if(command==20)", source)


if __name__ == "__main__":
    unittest.main()
