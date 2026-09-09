from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from phase10_sharc_96khz_manifest import analyze

IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"


class Sharc96KhzManifestTests(unittest.TestCase):
    def test_exact_96khz_static_manifest(self):
        report = analyze(IMAGE.read_bytes())
        self.assertEqual(report["rate_hz"], 96000)
        self.assertEqual(report["application_rate_query"]["replacement_instruction_word"], "0f1c00017700")
        self.assertFalse(report["sport_contract"]["format_rewrite_required"])
        self.assertFalse(report["sport_contract"]["dma_service_cadence_proven"])
        self.assertFalse(report["coherent_transition_complete"])

    def test_wrong_image_fails_closed(self):
        damaged = bytearray(IMAGE.read_bytes())
        damaged[0] ^= 1
        with self.assertRaises(ValueError):
            analyze(bytes(damaged))


if __name__ == "__main__":
    unittest.main()
