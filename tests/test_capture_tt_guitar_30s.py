import sys
import struct
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from capture_tt_guitar_30s import pcm_summary, preflight, CAPTURE, FRAMES


class GuitarCaptureTests(unittest.TestCase):
    def test_exact_device_and_sample_limit(self):
        self.assertEqual(CAPTURE[CAPTURE.index('-D') + 1], 'hw:TT,0')
        self.assertEqual(CAPTURE[CAPTURE.index('-s') + 1], str(1440000))
        self.assertEqual(FRAMES, 1440000)

    def test_pcm_sign_channel_and_alignment(self):
        result = pcm_summary(struct.pack('<4i', -2147483648, 256, 0, 1))
        self.assertEqual(result['frames'], 2)
        self.assertFalse(result['complete_30_seconds'])
        self.assertEqual(result['channels'][0]['peak_abs'], 2147483648)
        self.assertEqual(result['channels'][1]['nonzero_low_byte_samples'], 1)
        with self.assertRaises(ValueError): pcm_summary(b'\0')

    def test_pending_reboot_stops_before_new_commands(self):
        calls = []
        def command(*args):
            calls.append(args)
            return 'bridge_state=3'
        with self.assertRaises(ValueError): preflight(command, Path('unused'))
        self.assertEqual(calls, [('bridge-status',)])


if __name__ == '__main__': unittest.main()
