import json
from pathlib import Path
import unittest

from tools.phase10_lpc_channel_path_inventory import analyze


ROOT = Path(__file__).resolve().parents[1]
SUMMARY = (ROOT / "evidence/derived/firmware/phase6-lpc-peripheral-summary.json").read_bytes()
MANUAL = (ROOT / "evidence/reference/nxp/UM10430.txt").read_bytes()


class ChannelPathInventoryTests(unittest.TestCase):
    def test_exact_stock_path_is_one_stereo_i2s_block(self):
        result = analyze(SUMMARY, MANUAL)
        self.assertEqual(result["stock_usb_facing_audio_block"], "I2S0")
        self.assertEqual(result["i2s1_direct_references"], 0)
        self.assertIn("at most one stereo pair", result["conclusion"])
        self.assertIs(result["device_accessed"], False)
        self.assertIs(result["write_authorized"], False)

    def test_modified_summary_is_rejected(self):
        changed = json.loads(SUMMARY)
        changed["peripherals"]["I2S1"] = {"references": 1}
        with self.assertRaisesRegex(ValueError, "unexpected LPC peripheral summary"):
            analyze((json.dumps(changed) + "\n").encode(), MANUAL)

    def test_modified_manual_is_rejected(self):
        changed = MANUAL.replace(b"stereo or mono audio", b"TDM audio          ", 1)
        with self.assertRaisesRegex(ValueError, "unexpected NXP UM10430 text"):
            analyze(SUMMARY, changed)
