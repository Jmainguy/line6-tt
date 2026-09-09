from pathlib import Path
import tempfile
import unittest

from tools.phase10_board_component_inventory import SOURCES, inventory


ROOT = Path(__file__).resolve().parents[1]


class BoardComponentInventoryTests(unittest.TestCase):
    def test_sources_and_target_ratios_are_pinned(self):
        report = inventory(ROOT)
        self.assertEqual(report["master_clock_hz"], 24_576_000)
        self.assertEqual(report["implementation_order"], [96_000, 192_000])
        self.assertEqual(
            [(r["sample_rate_hz"], r["mclk_lrck_ratio"])
             for r in report["supported_target_ratios"]],
            [(48_000, 512), (96_000, 256), (192_000, 128)],
        )
        self.assertEqual(report["components"]["U8"], "CS4272-CZZ stereo ADC/DAC")
        self.assertEqual(report["components"]["U9"], "CS4392-KZZ stereo DAC")

    def test_modified_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for _, (relative, _) in SOURCES.items():
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / relative).read_bytes())
            first = root / next(iter(SOURCES.values()))[0]
            first.write_bytes(first.read_bytes() + b"changed")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                inventory(root)


if __name__ == "__main__":
    unittest.main()
