import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_property_semantics import build  # noqa: E402


class PropertySemanticsTests(unittest.TestCase):
    def test_complete_catalog_and_observed_enum_domains(self):
        result = build(
            (ROOT / "evidence/derived/firmware/phase10/full-model-catalog-v2.json").read_bytes(),
            (ROOT / "evidence/derived/versions/2.61.00/l6ia/image-00-decoded.bin").read_bytes(),
            (ROOT / "evidence/derived/firmware/phase10/native-tone-schema-v2.json").read_bytes(),
            (ROOT / "evidence/derived/l6ia/image-05-decoded.bin").read_bytes(),
            (ROOT / "tmp/Line.6.Remote.apk").read_bytes(),
        )
        self.assertEqual(result["property_count"], 835)
        self.assertEqual(
            result["editor_counts"],
            {"boolean": 21, "bounded-integer": 4, "labeled-integer": 43, "scalar-with-normalized-setter": 762, "internal-fixed-eq-filter-type": 5},
        )
        self.assertEqual(result["observed_enum_bindings_validated"], 43)
        self.assertEqual(result["observed_float_bindings_checked"], 446)
        self.assertEqual(len(result["float_catalog_bound_exceptions"]), 1)
        properties = [prop for model in result["models"] for prop in model["properties"]]
        sync = [prop for prop in properties if prop["name"] == "SyncSelect"]
        self.assertEqual(len(sync), 42)
        visible_sync = [prop for prop in sync if prop["semantics"]["labels_resolved"]]
        self.assertEqual(len(visible_sync), 40)
        self.assertTrue(all(prop["semantics"]["choice_labels"][0] == "Off (tempo sync disabled)" for prop in visible_sync))
        self.assertTrue(all(prop["semantics"]["choice_labels"][1] == "whole" for prop in visible_sync))
        self.assertTrue(all(prop["semantics"]["choice_labels"][14] == "32nd" for prop in visible_sync))
        flow = next(model for model in result["models"] if model["name"] == "ToneMatchGuitarFlow")
        mix = [prop for prop in flow["properties"] if prop["name"].endswith("MixType")]
        self.assertTrue(all(prop["semantics"]["choice_labels"] == ["WetDry", "ModWetDry", "Wet"] for prop in mix))
        self.assertTrue(all(prop["semantics"]["write_authorized"] for prop in visible_sync + mix))
        self.assertTrue(all(not prop["semantics"]["write_authorized"] for prop in properties if prop["value_tag"] == 5))

    def test_hash_pins_fail_closed(self):
        catalog = bytearray((ROOT / "evidence/derived/firmware/phase10/full-model-catalog-v2.json").read_bytes())
        catalog[-2] ^= 1
        with self.assertRaisesRegex(ValueError, "catalog hash mismatch"):
            build(bytes(catalog), b"", None, b"", b"")


if __name__ == "__main__":
    unittest.main()
