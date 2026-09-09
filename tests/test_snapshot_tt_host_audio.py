import unittest
from tools.snapshot_tt_host_audio import descriptors


class DescriptorTests(unittest.TestCase):
    def test_lossless_records_including_unknown_types(self):
        raw = bytes([4, 255, 1, 2, 2, 4])
        records = descriptors(raw)
        self.assertEqual([r['offset'] for r in records], [0, 4])
        self.assertEqual(b''.join(bytes.fromhex(r['hex']) for r in records), raw)

    def test_truncation_and_nonadvancing_lengths(self):
        for raw in [b'\x02', b'\x00\x01', b'\x01\x01', b'\x03\x01',
                    b'\x02\x04\xff']:
            with self.assertRaises(ValueError):
                descriptors(raw)


if __name__ == '__main__':
    unittest.main()
