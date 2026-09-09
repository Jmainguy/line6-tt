import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from property_cache_layout import analyze


class CacheLayoutTests(unittest.TestCase):
    def test_pinned_context_and_initial_slots(self):
        image = (ROOT / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes()
        d = analyze(image)
        self.assertEqual(d["context"], 0x10003f60)
        self.assertEqual(d["root_pointer_address"], 0x100041b0)
        self.assertEqual(d["static_subscription"],
                         {"record": 0x10008e88, "descriptor": 0x10008eb0,
                          "callback_thumb": 0x10087a8d,
                          "listener_pointer_storage": 0x1000693c,
                          "property_identity": "unresolved", "freshness": "unproven"})
        self.assertEqual({p["name"]: p["initial_count"] for p in d["pools"]},
                         {"callbacks": 1, "pending": 15, "objects": 18, "listeners": 31})
        for p in d["pools"]:
            self.assertEqual(p["first_record"], p["storage"] + 8)
            self.assertEqual(len(p["record_addresses"]), p["initial_count"])
            self.assertLessEqual(p["records_end_exclusive"], p["storage"] + p["storage_size"])
            self.assertLess(p["storage"] + p["storage_size"] - p["records_end_exclusive"], p["stride"])

    def test_reject_unknown_image(self):
        with self.assertRaises(ValueError):
            analyze(bytes(100))
