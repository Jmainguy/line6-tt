from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from diff_phase6_state import differences, parse_capture  # noqa: E402


class DiffPhase6StateTests(unittest.TestCase):
    def capture(self, text: str) -> dict[tuple[str, str], str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.txt"
            path.write_text(text)
            return parse_capture(path)

    def test_labels_and_times_are_ignored_but_usb_volatility_is_classified(self) -> None:
        before = self.capture(
            "format=line6-tt-phase6-state-v1\nlabel=idle\nstarted=1\n"
            "section=usb0\nfrindex=0x1\nendpointlistaddr=0x20000000\nfinished=2\n"
        )
        after = self.capture(
            "format=line6-tt-phase6-state-v1\nlabel=stream\nstarted=2\n"
            "section=usb0\nfrindex=0x2\nendpointlistaddr=0x20000800\nfinished=3\n"
        )
        rows = differences(before, after)
        self.assertEqual(rows[0], ("usb0", "endpointlistaddr", "0x20000000", "0x20000800", False))
        self.assertEqual(rows[1], ("usb0", "frindex", "0x1", "0x2", True))

    def test_rejects_wrong_format_and_duplicate_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.capture("format=line6-tt-phase6-state-v1\n")
        with self.assertRaises(ValueError):
            self.capture("format=wrong\n")
        with self.assertRaises(ValueError):
            self.capture("format=line6-tt-phase6-state-v1\nsection=x\na=1\na=2\n")


if __name__ == "__main__":
    unittest.main()
