import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from scan_alternate_sram import analyze, REGIONS


class AlternateSramTests(unittest.TestCase):
    def test_exact_hardware_ranges_and_pinned_inventory(self):
        report = analyze((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
        self.assertEqual([r['bytes'] for r in report['regions']], [1744, 8028, 16384])
        self.assertEqual([len(r['literal_candidates']) for r in report['regions']], [0, 22, 177])
        self.assertFalse(report['placement_authorized'])
        for _, start, end in REGIONS:
            self.assertFalse(start < 0x2000C000 and end > 0x20004000)
        for region in report['regions']:
            for hit in region['literal_candidates']:
                self.assertTrue(region['start'] <= hit['value'] <= region['end'])
                self.assertEqual(hit['one_past_end'], hit['value'] == region['end'])

    def test_rejects_other_image(self):
        with self.assertRaises(ValueError):
            analyze(bytes(100))

    def test_instruction_bytes_are_candidates_not_proven_pointers(self):
        report = analyze((ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes())
        candidates = report['regions'][1]['literal_candidates']
        self.assertTrue(any(h['runtime'] == 0x1008668C and h['value'] == 0x20002500
                            for h in candidates))
        # Raw disassembly shows two MOVS instructions here, not a pointer load.
        self.assertFalse(report['placement_authorized'])
