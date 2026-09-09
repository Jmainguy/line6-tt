import sys
import unittest
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from analyze_firmware_corpus import numeric_bundle


class NumericIndexTests(unittest.TestCase):
    def test_bypass_payload_and_word_addressing(self):
        result = numeric_bundle((ROOT / 'evidence/derived/l6ia/image-06-decoded.bin').read_bytes())
        self.assertEqual(result['table_offset_words'], 6)
        entry = result['entries'][67]
        self.assertEqual((entry['word_count'], entry['file_offset'], entry['byte_length']),
                         (99, 0xa6850, 396))
        self.assertEqual(entry['sha256'], 'c79555eaee38207efec153f93e39afa6d2e54b8dd518eee58e7073e9871202a6')

    def test_invalid_table_and_payload_bounds(self):
        data = bytearray(64)
        struct.pack_into('<4I', data, 0, 0x28267e5e, 4, 1, 100)
        with self.assertRaises(ValueError): numeric_bundle(data)
        struct.pack_into('<I', data, 12, 6)
        struct.pack_into('<II', data, 24, 100, 0)
        with self.assertRaises(ValueError): numeric_bundle(data)


if __name__ == '__main__': unittest.main()
