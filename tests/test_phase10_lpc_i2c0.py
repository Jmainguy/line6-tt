import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LpcI2c0DriverTest(unittest.TestCase):
    def test_arm_and_host_compile_strictly(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            subprocess.run([
                "clang", "--target=arm-none-eabi", "-mcpu=cortex-m3", "-mthumb",
                "-Oz", "-ffreestanding", "-fno-builtin", "-Wall", "-Wextra",
                "-Werror", "-pedantic", "-I", str(ROOT / "firmware"), "-c",
                str(ROOT / "firmware/phase10-lpc-i2c0.c"), "-o", str(out / "arm.o")
            ], check=True)
            subprocess.run([
                "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                "-I", str(ROOT / "firmware"), "-c",
                str(ROOT / "firmware/phase10-lpc-i2c0.c"), "-o", str(out / "host.o")
            ], check=True)

    def test_protocol_is_bounded_and_fail_closed(self):
        source = (ROOT / "firmware/phase10-lpc-i2c0.c").read_text()
        for status in ("0x08u", "0x18u", "0x28u", "0x10u", "0x40u", "0x58u"):
            self.assertIn(status, source)
        self.assertIn("address > 0x7fu", source)
        self.assertIn("saved->active = 0u", source)
        self.assertIn("if (saved.active) (void)finish", source)
        self.assertIn("LPC_I2C0_WAIT_LIMIT 1000000u", source)
        self.assertIn("bus->registers[2] = saved->dat", source)
        self.assertIn("*bus->pin_config = saved->pin", source)


if __name__ == "__main__":
    unittest.main()
