import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import phase10_lpc_96khz_rewrite_sites as rewrite


def image() -> bytes:
    return (ROOT / "evidence/derived/firmware/image-00-arm.bin").read_bytes()


class RewriteSiteTests(unittest.TestCase):
    def test_all_resolved_sites_are_exact_and_nonoverlapping(self):
        report = rewrite.analyze(image())
        sites = report["in_place_sites"]
        spans = []
        for item in sites:
            start = item["file_offset"]
            length = len(bytes.fromhex(item["expected_hex"]))
            spans.append((start, start + length))
            self.assertEqual(len(bytes.fromhex(item["replacement_hex"])), length)
        self.assertTrue(all(left[1] <= right[0] for left, right in zip(sorted(spans), sorted(spans)[1:])))
        self.assertTrue(report["resolved_lpc_geometry_complete"])
        self.assertEqual(len(sites), 16)
        self.assertTrue(report["resolved_lpc_descriptor_complete"])
        self.assertFalse(report["coherent_transition_complete"])

    def test_descriptor_requires_high_halfword_fixup(self):
        descriptor = rewrite.analyze(image())["rate_descriptor"]
        self.assertEqual(descriptor["target_low_halfword"], "0x7700")
        self.assertEqual(descriptor["target_high_halfword"], 1)
        self.assertFalse(descriptor["single_constant_patch_sufficient"])
        self.assertTrue(descriptor["same_size_five_instruction_rewrite_resolved"])

    def test_wrong_image_fails_closed(self):
        damaged = bytearray(image())
        damaged[0] ^= 1
        with self.assertRaisesRegex(ValueError, "unexpected exact stock"):
            rewrite.analyze(bytes(damaged))

    def test_changed_site_fails_closed(self):
        damaged = bytearray(image())
        damaged[rewrite.SITES[0]["file_offset"]] ^= 1
        with self.assertRaises(ValueError):
            rewrite.analyze(bytes(damaged))


if __name__ == "__main__":
    unittest.main()
