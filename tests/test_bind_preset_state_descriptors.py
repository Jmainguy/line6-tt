import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from bind_preset_state_descriptors import bind
from decode_working_presets import read_saved


class StateBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (ROOT / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()
        cls.report = read_saved(ROOT / 'evidence/acquisitions/tt-original-pass1.img', cls.image)

    def test_all_saved_states_bind(self):
        result = bind(self.report, self.image)
        self.assertEqual(sum(len(o['properties']) for p in result['presets']
                             for o in p['objects']), 5900)
        root = result['presets'][0]['objects'][0]
        ids = {p['state']['name']: p['state']['descriptor_id'] for p in root['properties']}
        self.assertEqual(ids['CabEnableState'], 20)
        self.assertEqual(ids['GateEnableState'], 19)
        self.assertEqual(ids['PostCompEnableState'], 11)
        self.assertFalse(result['write_authorized'])

    def test_wrong_catalog_rejected(self):
        with self.assertRaises(ValueError):
            bind(self.report, self.image[:-1])

    def test_wrong_model_and_property_rejected(self):
        report = copy.deepcopy(self.report)
        report['presets'][0]['objects'][0]['models'] = []
        with self.assertRaises(ValueError):
            bind(report, self.image)
        report = copy.deepcopy(self.report)
        report['presets'][0]['objects'][0]['properties'][0]['property_symbol']['runtime_id'] = 0xffffffff
        with self.assertRaises(ValueError):
            bind(report, self.image)
