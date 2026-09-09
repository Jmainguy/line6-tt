import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "a8eb4517fb6901dca9c9982fd6848d0f5525f364071b64cde69d8f7ffb462c66"


class I2cAddressProbeAgentTest(unittest.TestCase):
    def test_deterministic_bounded_build(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            subprocess.run([ROOT / "tools/build_phase10_i2c_address_probe_agent.sh", first], check=True)
            subprocess.run([ROOT / "tools/build_phase10_i2c_address_probe_agent.sh", second], check=True)
            a=(Path(first)/"i2c-address-probe-agent.bin").read_bytes()
            b=(Path(second)/"i2c-address-probe-agent.bin").read_bytes()
            self.assertEqual(a,b)
            self.assertLessEqual(len(a),0x1c00)
            self.assertEqual(hashlib.sha256(a).hexdigest(),EXPECTED)

    def test_one_fixed_address_no_payload_and_bounded_waits(self):
        source=(ROOT/"firmware/phase10-i2c-address-probe-agent.c").read_text()
        self.assertIn("i2c[2]=0x82u",source)
        self.assertIn("WAIT_LIMIT=1000000u",source)
        self.assertNotIn("0x83u",source)
        self.assertIn("old_sfs!=0u||old_con!=0u||i2c[1]!=0xf8u",source)
        self.assertIn("i2c[4]=old_sclh;i2c[5]=old_scll;*sfs=old_sfs",source)
        self.assertIn("i2c[2]=old_dat",source)


if __name__=="__main__":
    unittest.main()
