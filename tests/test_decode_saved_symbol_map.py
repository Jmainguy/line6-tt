import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from decode_saved_symbol_map import analyze, OBJECT_OFFSET, OBJECT_SIZE


class SavedSymbolMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / 'evidence/acquisitions/tt-original-pass1.img').open('rb') as source:
            source.seek(OBJECT_OFFSET)
            cls.data = source.read(OBJECT_SIZE)
        cls.image5 = (ROOT / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()

    def test_real_map_and_embedded_catalog(self):
        report = analyze(self.data, self.image5)
        self.assertEqual(len(report['entries']), 953)
        self.assertEqual(report['runtime_count'], 944)
        self.assertFalse(report['current_device_state'])
        self.assertEqual(len({e['runtime_id'] for e in report['entries']
                              if e['runtime_id'] is not None}), 944)

    def test_reject_corrupt_layout_catalog_and_inverse(self):
        for offset in (0, 4, 8, 12, 16, 20, 24, 0x80208, 0x200):
            with self.subTest(offset=offset):
                damaged = bytearray(self.data)
                damaged[offset] ^= 0x80
                with self.assertRaises(ValueError):
                    analyze(damaged, self.image5)

    def test_reject_truncation_and_out_of_range_target(self):
        with self.assertRaises(ValueError):
            analyze(self.data[:-1], self.image5)
        damaged = bytearray(self.data)
        damaged[0x40200:0x40204] = (944).to_bytes(4, 'little')
        with self.assertRaises(ValueError):
            analyze(damaged, self.image5)
