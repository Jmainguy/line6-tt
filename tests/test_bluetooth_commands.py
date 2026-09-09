from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from analyze_bluetooth_commands import analyze


class BluetoothCommandTests(unittest.TestCase):
    def test_exact_stock_commands(self):
        image = (ROOT / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes()
        result = analyze(image)
        commands = {c["literal"]: c["command"] for c in result["commands"]}
        self.assertEqual(commands["0x100108b0"], "SET BT NAME ")
        self.assertEqual(commands["0x1001064c"], "SET BT PAGEMODE 4 8000 1\r")
        self.assertEqual(commands["0x1001048c"], "IAPCP RESET\r")
        self.assertEqual(len(commands), 9)
        events = result["event_prefixes"]
        self.assertEqual(len(events), 16)
        self.assertEqual(events[8]["prefix"], "RING")
        self.assertEqual(events[9]["prefix"], "CONNECT")
        self.assertEqual(events[10]["prefix"], "NO CARRIER")
        self.assertEqual(events[15]["prefix"], "SET PROFILE IAP")

    def test_unknown_image_rejected(self):
        with self.assertRaises(ValueError):
            analyze(bytes(1024))
