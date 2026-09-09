"""Standard-library tests remain runnable after temporary environments vanish."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from analyze_master_level_table import analyze


class MasterTableTest(unittest.TestCase):
    def test_pinned_table(self):
        result = analyze((ROOT/'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
        self.assertEqual(result['file_offset'], 0x17ff0)
        self.assertEqual(result['catalog_key'], 0x260)
        levels = result['levels']
        expected = [0, .09, .105, .115, .16, .2, .24, .28, .32, .36,
                    .4, .44, .48, .52, .563, .607, .651, .695, .738,
                    .782, .825, .869, .913, .956, 1]
        self.assertEqual(len(levels), len(expected))
        for index, (level, value) in enumerate(zip(levels, expected)):
            self.assertEqual(level['index'], index)
            self.assertAlmostEqual(level['value'], value, places=6)
        self.assertEqual(levels[0]['raw_word'], '00000000')
        self.assertEqual(levels[-1]['raw_word'], '3f800000')

    def test_wrong_source_rejected(self):
        with self.assertRaises(ValueError):
            analyze(bytes(128))
