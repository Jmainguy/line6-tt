import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from phase10_converter_restrap_manifest import build  # noqa: E402


class ConverterRestrapManifestTest(unittest.TestCase):
    def setUp(self):
        self.result = build(
            ROOT / "evidence/source/schematics/line6-amplifi-tt-p31-1-main-rev-a.pdf"
        )

    def test_96_changes_only_two_rate_inputs(self):
        stock = self.result["states"]["48000"]
        target = self.result["states"]["96000"]
        changed = {key for key in stock if stock[key] != target[key]}
        self.assertEqual(changed, {"U8_M1", "U9_M3"})

    def test_192_is_deferred_quad_state(self):
        self.assertEqual(set(self.result["states"]["192000"].values()), {1})
        self.assertEqual(self.result["paired_control_lines"]["truth_table"]["11"], 192000)

    def test_manifest_never_authorizes_mutation(self):
        self.assertFalse(self.result["hardware_change_authorized"])
        self.assertFalse(self.result["firmware_flash_authorized"])


if __name__ == "__main__":
    unittest.main()
