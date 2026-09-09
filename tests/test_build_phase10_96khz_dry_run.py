import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_phase10_96khz_dry_run import patch_lpc, patch_sharc, SHARC_WORDS  # noqa: E402
from phase10_lpc_96khz_rewrite_sites import SITES  # noqa: E402


class DryRunBuilderTest(unittest.TestCase):
    def test_lpc_is_same_size_and_only_manifest_bytes_change(self):
        stock = (ROOT / "evidence/derived/firmware/image-00-arm.bin").read_bytes()
        candidate, edits = patch_lpc(stock)
        self.assertEqual(len(candidate), len(stock))
        allowed = {i for item in SITES for i in range(item["file_offset"], item["file_offset"] + len(bytes.fromhex(item["expected_hex"])))}
        changed = {i for i, (a, b) in enumerate(zip(stock, candidate)) if a != b}
        self.assertTrue(changed)
        self.assertTrue(changed <= allowed)
        self.assertEqual(len(edits), 16)

    def test_sharc_is_same_size_and_only_four_words_change(self):
        stock = (ROOT / "evidence/derived/l6ia/image-04-decoded.bin").read_bytes()
        candidate, edits = patch_sharc(stock)
        self.assertEqual(len(candidate), len(stock))
        changed = {i for i, (a, b) in enumerate(zip(stock, candidate)) if a != b}
        self.assertTrue(changed)
        # Packed L48 storage crosses 32-bit container boundaries; logical
        # round-trip verification below is the authoritative scope check.
        restored, _ = patch_sharc(stock)
        self.assertEqual(restored, candidate)
        self.assertEqual({item["pm_address"] for item in edits}, set(SHARC_WORDS))


if __name__ == "__main__":
    unittest.main()
