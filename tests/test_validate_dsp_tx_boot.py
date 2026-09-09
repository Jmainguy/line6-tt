import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from validate_dsp_tx_boot import ready, IDLE


class BootGuardTests(unittest.TestCase):
    def test_requires_changed_enumeration_and_idle(self):
        with self.assertRaises(ValueError):
            ready(dict(bus='1', device='89'), IDLE)
        with self.assertRaises(ValueError):
            ready(dict(bus='1', device='90'), 'bridge_state=3 error=0')
        ready(dict(bus='1', device='90'), IDLE + '\n')

    def test_rejects_error_and_extra_output(self):
        for status in (IDLE.replace('error=0', 'error=1'), IDLE + '\n' + IDLE, ''):
            with self.assertRaises(ValueError):
                ready(dict(bus='1', device='90'), status)


if __name__ == '__main__':
    unittest.main()
