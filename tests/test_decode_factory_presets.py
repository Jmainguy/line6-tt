import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from build_stock_card_image import read_slot
from decode_factory_presets import analyze, BANK_SHA


class FactoryPresetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = (ROOT / 'evidence/derived/l6ia/image-09-decoded.bin').read_bytes()

    def test_all_real_factory_streams(self):
        report = analyze(self.bank)
        self.assertEqual(len(report['presets']), 100)
        self.assertEqual(sum(len(p['decoded']['records']) for p in report['presets']), 12688)
        previous_end = 0
        for selection, preset in enumerate(report['presets']):
            self.assertEqual(preset['selection'], selection)
            self.assertEqual(preset['internal_id'], selection + 9)
            self.assertGreaterEqual(preset['stream_offset'], previous_end)
            previous_end = preset['stream_offset'] + preset['stream_bytes']
            self.assertEqual(preset['decoded']['records'][-1]['end'], preset['stream_bytes'])
        first = report['presets'][0]
        self.assertEqual(first['stream_offset'], 0x9800)
        self.assertEqual(first['stream_bytes'], 1212)
        self.assertEqual(bytes.fromhex(first['decoded']['records'][2]['payload_hex']),
                         b'Fidelity Rhythm\0')

    def test_saved_card_factory_slot_equals_official_bank(self):
        with (ROOT / 'evidence/acquisitions/tt-original-pass1.img').open('rb') as source:
            version, payload = read_slot(source.fileno(), 9, 0x09800000)
        self.assertEqual(version, 0x02600000)
        self.assertEqual(hashlib.sha256(payload).hexdigest(), BANK_SHA)
        self.assertEqual(payload, self.bank)

    def test_reject_changed_bank(self):
        damaged = bytearray(self.bank)
        damaged[0x9800] ^= 1
        with self.assertRaises(ValueError):
            analyze(damaged)


if __name__ == '__main__':
    unittest.main()
