from pathlib import Path
import hashlib
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD1 = ROOT / "evidence/derived/firmware/phase10/usb-gap-reader-agent-v1/build1/reader.bin"
BUILD2 = ROOT / "evidence/derived/firmware/phase10/usb-gap-reader-agent-v1/build2/reader.bin"


class UsbGapReaderAgentTests(unittest.TestCase):
    def test_deterministic_header_and_bounds(self):
        first, second = BUILD1.read_bytes(), BUILD2.read_bytes()
        self.assertEqual(first, second)
        self.assertEqual(hashlib.sha256(first).hexdigest(),
                         "ca5aaae80ad38e0d3a90d0f107dfe4b90a5a313027bb570bae7ebd6cff7c0f45")
        self.assertEqual(struct.unpack_from("<5I", first),
                         (0x31544741, 1, len(first), 32, 1))
        self.assertLessEqual(len(first), 0x1C00)

    def test_compiler_uses_one_bounded_base_and_explicit_gap_delta(self):
        data = BUILD1.read_bytes()
        # -Oz folds 0x2000d480 into 0x20001080 + 0xc400 and derives the second
        # range with the source-level +0x400 delta. Pin those exact constants.
        self.assertIn(struct.pack("<I", 0x20001080), data)
        self.assertIn(bytes.fromhex("00f58061"), data)  # add.w r1,r0,#0x400
        for unsafe in (0x2000D400, 0x2000D800, 0x2000DC00, 0x20010000):
            self.assertNotIn(struct.pack("<I", unsafe), data)


if __name__ == "__main__":
    unittest.main()
