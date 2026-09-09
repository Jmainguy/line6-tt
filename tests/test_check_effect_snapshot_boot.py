from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_effect_snapshot_boot import collect, IDENTITY

IDLE = 'bridge_state=0 error=0 total_length=0 next_packet=0 payload_crc=0x00000000'


class BootCheckTests(unittest.TestCase):
    def run_case(self, overrides=None):
        record = {'commands': [], 'observation_passed': False}
        calls = []
        def run(args, **kwargs):
            self.assertEqual(kwargs['timeout'], 45)
            name = args[-1]
            calls.append(name)
            default = {'bridge-status': IDLE, 'build-id': IDENTITY,
                       'effect-shadows': 'source=local_shadow atomic=false dsp_acknowledged=unknown bypass=unproven'}
            code, output = (overrides or {}).get(name, (0, default.get(name, 'decoded')))
            return subprocess.CompletedProcess(args, code, output, '')
        return record, calls, run

    def test_success_is_read_only_and_ordered(self):
        record, calls, run = self.run_case()
        collect('client', record, run)
        self.assertTrue(record['observation_passed'])
        self.assertEqual(calls, ['bridge-status', 'build-id', 'effect-shadows', 'version',
                                'companion-signature', 'audio-clock-snapshot',
                                'i2s0-snapshot', 'usb0-snapshot', 'gpdma-snapshot', 'bridge-status'])

    def test_preboot_and_wrong_identity_stop_before_snapshot(self):
        for override, expected in [({'bridge-status': (0, 'bridge_state=3')}, ['bridge-status']),
                                   ({'build-id': (0, 'wrong')}, ['bridge-status', 'build-id'])]:
            record, calls, run = self.run_case(override)
            with self.assertRaises(ValueError):
                collect('client', record, run)
            self.assertEqual(calls, expected)
            self.assertFalse(record['observation_passed'])

    def test_failure_preserves_results_and_stops(self):
        record, calls, run = self.run_case({'effect-shadows': (1, 'bad framing')})
        with self.assertRaises(ValueError):
            collect('client', record, run)
        self.assertEqual(calls, ['bridge-status', 'build-id', 'effect-shadows'])
        self.assertEqual(record['commands'][-1]['exit_code'], 1)
        self.assertFalse(record['observation_passed'])
