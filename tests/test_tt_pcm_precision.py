import sys
import unittest
import struct
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from analyze_tt_pcm_precision import analyze


class PrecisionTests(unittest.TestCase):
    def test_float32_precision_not_fixed_24_bit_alignment(self):
        report = analyze(struct.pack('<4i', 1, 16777217, 128, -2147483648))
        self.assertEqual(report['channels'][0]['nonzero_low_byte_samples'], 2)
        self.assertEqual(report['channels'][0]['not_exactly_representable_as_float32'], 0)
        self.assertEqual(report['channels'][1]['not_exactly_representable_as_float32'], 1)
        self.assertEqual(report['channels'][1]['near_full_scale_samples'], 1)

    def test_repeated_extrema_are_counts_not_clipping_claims(self):
        report = analyze(struct.pack('<4i', 100, -100, 100, -100))
        self.assertEqual(report['channels'][0]['count_at_max'], 2)
        self.assertEqual(report['channels'][0]['near_full_scale_samples'], 0)
        self.assertAlmostEqual(report['channels'][0]['normalized_rms'], 100/(2**31))

    def test_rejects_empty_and_partial_frame(self):
        for raw in (b'', bytes(4), bytes(9)):
            with self.assertRaises(ValueError): analyze(raw)


if __name__ == '__main__': unittest.main()
