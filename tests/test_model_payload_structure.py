import sys
import unittest
import struct
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from model_payload_structure import analyze, partition


class PayloadStructureTests(unittest.TestCase):
    def test_entire_pinned_corpus_and_bypass_boundaries(self):
        report = analyze((ROOT / 'evidence/derived/l6ia/image-06-decoded.bin').read_bytes())
        self.assertEqual(report['checked_entries'], list(range(1, 351)))
        self.assertEqual(report['unsupported_header_entries'], [0])
        self.assertEqual([(r['offset_words'], len(r['raw_words']))
            for r in report['bypass']['partition']['regions']],
            [(27, 12), (39, 32), (71, 16), (87, 8), (95, 4)])

    def test_bad_offsets_counts_headers_and_truncation(self):
        payload = (ROOT / 'evidence/derived/l6ia/image-06-decoded.bin').read_bytes()[0xa6850:0xa69dc]
        for field, value in [(0, 2), (2, 12), (3, 0xffffffff), (6, 40), (9, 1)]:
            bad = bytearray(payload)
            struct.pack_into('<I', bad, field * 4, value)
            with self.assertRaises(ValueError): partition(bad)
        for bad in [payload[:-1], payload[:-4], payload + bytes(4), b'']:
            with self.assertRaises(ValueError): partition(bad)
        with self.assertRaises(ValueError): analyze(b'wrong image')


if __name__ == '__main__': unittest.main()
