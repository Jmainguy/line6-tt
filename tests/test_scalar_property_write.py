import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from proxy_message import decode_scalar_property_write, decode_property_read


class ScalarWriteTests(unittest.TestCase):
    def frame(self, value=0x3F800000):
        return struct.pack('<5I', 0x05000003, 0xFFFFFFFF, 0x1234, 0x251, value)

    def test_exact_shape_and_raw_bits(self):
        for value in (0, 1, 0x3F800000, 0x7FC00000, 0xFFFFFFFF):
            result = decode_scalar_property_write(self.frame(value))
            self.assertEqual((result.object_handle, result.property_id, result.value_bits),
                             (0x1234, 0x251, value))

    def test_wrong_header_and_reserved_identifier(self):
        for first, request in ((0x08000003, 0xFFFFFFFF), (0x05000002, 0xFFFFFFFF),
                               (0x05000003, 0), (0x05000003, 1)):
            with self.assertRaises(ValueError):
                decode_scalar_property_write(struct.pack('<2I', first, request) + self.frame()[8:])

    def test_truncation_and_extra_data(self):
        for length in range(20):
            with self.assertRaises(ValueError):
                decode_scalar_property_write(self.frame()[:length])
        with self.assertRaises(ValueError):
            decode_scalar_property_write(self.frame() + bytes(4))

    def test_reads_and_writes_cannot_be_confused(self):
        read = struct.pack('<4I', 0x08000002, 42, 0x1234, 0x251)
        self.assertEqual(decode_property_read(read).request_word, 42)
        with self.assertRaises(ValueError):
            decode_scalar_property_write(read)
        with self.assertRaises(ValueError):
            decode_property_read(self.frame())


if __name__ == '__main__':
    unittest.main()
