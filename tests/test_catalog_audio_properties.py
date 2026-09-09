import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from catalog_audio_properties import analyze, bypass_metadata, scalar_read_candidates


class AudioCatalogTests(unittest.TestCase):
    def test_read_wire_ids_are_projected_not_catalog_symbols(self):
        result = scalar_read_candidates((ROOT / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
        items = {(p['model'], p['name']): p for p in result['candidates']}
        for model, name, key, tag, wire in (
            ('ToneMatchDesktopMain', 'GuitEnable', 0x25f, 2, 3),
            ('ToneMatchGuitarFlow', 'FX1Enable', 0x240, 1, 15),
            ('ToneMatchGuitarFlow', 'CabEnable', 0x246, 1, 21),
            ('ToneMatchGuitarFlow', 'GateEnable', 0x245, 1, 20),
            ('Tuner', 'Enable', 0x251, 2, 3),
        ):
            p = items[model, name]
            self.assertEqual((p['catalog_key'], p['value_tag'], p['wire_property_id']),
                             (key, tag, wire))
        self.assertTrue(all(p['object_handle'] is None and
                            not p['live_binding_verified'] and
                            not p['submission_authorized'] for p in result['candidates']))
        with self.assertRaises(ValueError):
            scalar_read_candidates(b'unknown')

    def test_exact_audio_models(self):
        result = analyze((ROOT / "evidence/derived/l6ia/image-05-decoded.bin").read_bytes())
        models = {m["model_index"]: m for m in result["models"]}
        self.assertEqual(set(models), {0, 66, 348, 349})
        self.assertEqual(models[66]['properties'], [])
        self.assertEqual(models[66]['outputs'], [])
        self.assertEqual(len(models[0]["properties"]), 8)
        self.assertEqual(len(models[348]["properties"]), 25)
        properties = {p["name"]: p for p in models[348]["properties"]}
        self.assertEqual(properties["GateEnable"]["symbol_id"], 0x245)
        self.assertEqual(properties["CabEnable"]["symbol_id"], 0x246)
        self.assertEqual(properties["StudioMode"]["symbol_id"], 0x247)
        self.assertEqual(properties["CabEnable"]["file_offset"], 0x14db8 + 20 * 32)
        self.assertEqual(models[349]["name"], "Tuner")
        self.assertEqual(len(models[349]["properties"]), 3)
        self.assertEqual(models[349]["outputs"], [dict(index=0, file_offset=0xec3c,
            symbol_id=0x252, name="Note", raw_words=[0, 0x154b8, 0x252, 3, 1, 0, 0x41400000])])

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError):
            analyze(b"not firmware")

    def test_bypass_metadata_is_exact_pinned_catalog_not_runtime(self):
        image = (ROOT / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes()
        result = bypass_metadata(image)
        self.assertEqual(result['model_file_offset'], 0x6c38)
        triples = result['metadata_triples']
        self.assertEqual([x['file_offset'] for x in triples], list(range(0x174b0, 0x174f8, 12)))
        self.assertEqual({x['key_symbol']: x['value_symbol'] for x in triples}, {
            'quickEditCategory': 'Amp', 'displayName': 'No Amp', 'volume': '0.57',
            'mic': '0', 'studioCab': 'NoCabinet', 'liveCab': 'NoCab4x12'})
        self.assertTrue(all(x['raw_words'][1] == 7 for x in triples))
        self.assertEqual(len(result['memberships']), 1)
        member = result['memberships'][0]
        self.assertEqual((member['group_index'], member['group_symbol'],
                          member['ordinal'], member['model_index']), (7, 'Amp', 64, 66))
        self.assertEqual(member['group_file_offset'], 0xab70)
        self.assertEqual(member['member_file_offset'], 112960 + 64 * 4)
        with self.assertRaises(ValueError):
            bypass_metadata(image[:-1])
