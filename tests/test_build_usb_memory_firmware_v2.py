from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "build_usb_memory_firmware_v2", ROOT / "tools" / "build_usb_memory_firmware_v2.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class UsbMemoryFirmwareV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.stock = (ROOT / "evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").read_bytes()

    def test_build_is_deterministic_and_preserves_images(self) -> None:
        first, manifest = MODULE.build(
            self.stock, MODULE.EXPECTED_ENTRY, MODULE.EXPECTED_COPY
        )
        second, _ = MODULE.build(
            self.stock, MODULE.EXPECTED_ENTRY, MODULE.EXPECTED_COPY
        )
        self.assertEqual(first, second)
        self.assertFalse(manifest["writes_enabled"])
        self.assertTrue(manifest["protected_images_1_through_9_exact"])

    def test_rejects_any_unreviewed_patch_byte(self) -> None:
        bad = bytearray(MODULE.EXPECTED_COPY)
        bad[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "unexpected copy patch"):
            MODULE.build(self.stock, MODULE.EXPECTED_ENTRY, bytes(bad))


if __name__ == "__main__":
    unittest.main()
