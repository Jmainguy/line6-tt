import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_tone_editor_allowlist import build


class ToneEditorAllowlistTests(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / "evidence/derived/firmware/phase6/working-preset-state-bindings.json"

    def test_closed_typed_allowlist(self):
        result = build(self.path.read_bytes())
        controls = {item["state_name"]: item for item in result["controls"]}
        self.assertEqual(len(controls), 23)
        self.assertEqual(controls["FX3MixState"]["descriptor_id"], 0)
        self.assertEqual(controls["ChannelVolumeState"]["descriptor_id"], 18)
        self.assertEqual(controls["CabEnableState"]["descriptor_id"], 20)
        self.assertEqual(controls["FX1MixTypeState"]["kind"], "enum")
        self.assertEqual(controls["FX1MixState"]["maximum"], 1.0)
        self.assertFalse(result["policy"]["raw_descriptor_ids_exposed"])
        self.assertFalse(result["policy"]["authorized_to_send"])
        self.assertEqual({x["state_name"] for x in result["excluded"]},
                         {"headphoneState", "StudioModeState"})

    def test_wrong_or_policy_modified_corpus_rejected(self):
        with self.assertRaises(ValueError):
            build(b"not json")
        source = json.loads(self.path.read_text())
        source["write_authorized"] = True
        with self.assertRaises(ValueError):
            build(json.dumps(source).encode())


if __name__ == "__main__":
    unittest.main()
