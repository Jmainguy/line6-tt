import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from stock_startup_ranges import analyze, conflicts


class StartupRangesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        cls.report = analyze(cls.image)

    def test_exact_startup_reservations(self):
        self.assertEqual([(r['name'], r['start'], r['end'])
                          for r in self.report['reservations'][3:]], [
            ('startup_zero', 0x10000000, 0x10008EDC),
            ('initial_process_stack', 0x10016B1C, 0x1001711C),
            ('initial_stack_guard', 0x1001711C, 0x1001731C)])
        self.assertEqual([w['destination'] for w in self.report['fixed_writes']],
                         [0x10016274, 0x10016214, 0x1001627C, 0x10009150])

    def test_rejects_previous_stack_placement(self):
        self.assertEqual(conflicts(self.report, 0x10016B1C, 596),
                         ['initial_process_stack'])
        self.assertIn('initial_stack_guard', conflicts(self.report, 0x1001731B, 2))
        self.assertEqual(conflicts(self.report, 0x1001731C, 596), [])

    def test_tail_is_only_startup_nonoverlap(self):
        self.assertEqual(conflicts(self.report, 0x10089930, 1744), [])
        self.assertEqual(conflicts(self.report, 0x1008992F, 2), ['primary_1'])
        self.assertFalse(self.report['complete_runtime_ownership'])
        self.assertFalse(self.report['placement_authorized'])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            analyze(bytes(len(self.image)))
        for start, size in ((-1, 1), (0, 0), (0xFFFFFFFF, 2)):
            with self.assertRaises(ValueError):
                conflicts(self.report, start, size)


if __name__ == '__main__':
    unittest.main()
