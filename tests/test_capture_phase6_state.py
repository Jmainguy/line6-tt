from pathlib import Path
import unittest


class CapturePhase6StateTests(unittest.TestCase):
    def test_capture_is_fail_closed_and_contains_every_bounded_decoder(self) -> None:
        text = (Path(__file__).parents[1] / "tools/capture_phase6_state.sh").read_text()
        self.assertIn("set -euo pipefail", text)
        self.assertIn("refusing to overwrite evidence", text)
        for command in (
            "version",
            "bridge-status",
            "companion-signature",
            "audio-clock-snapshot",
            "i2s0-snapshot",
            "usb0-snapshot",
            "gpdma-snapshot",
        ):
            self.assertIn(f'"$client" {command}', text)
        self.assertLess(text.index("bridge_status_before"), text.index("audio_clock"))
        self.assertLess(text.index("gpdma"), text.index("bridge_status_after"))


if __name__ == "__main__":
    unittest.main()
