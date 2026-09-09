import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from decode_dsp_tx_ring import CAPACITY, STORAGE, decode, decode_transcript


def snapshot(dispatched=0, released=0, reserved=0, published=0):
    return struct.pack('<8I', STORAGE, CAPACITY, dispatched % CAPACITY,
                       reserved % CAPACITY, dispatched, released, reserved, published)


class TxRingTests(unittest.TestCase):
    def transcript(self, data):
        return 'atomic=false submission_authorized=false raw=[' + ', '.join(
            f'{word:08x}' for word in struct.unpack('<8I', data)) + ']\n'

    def test_native_transcript(self):
        import hashlib
        data = snapshot(dispatched=408, released=400, reserved=408, published=408)
        result = decode_transcript(self.transcript(data))
        self.assertEqual(result['metadata_sha256'], hashlib.sha256(data).hexdigest())
        self.assertEqual(result['plausible_free_bytes'], 504)
        self.assertFalse(result['submission_authorized'])

    def test_transcript_rejects_ambiguous_or_truncated_input(self):
        text = self.transcript(snapshot())
        for bad in (text + text, text[:-3], text.replace(', 00000000', '', 1),
                    text.replace('atomic=false', 'atomic=true'), text + 'extra',
                    text.replace('10008a0c', '0x10008a0c')):
            with self.assertRaises(ValueError):
                decode_transcript(bad)

    def test_transcript_keeps_inconsistent_observation(self):
        data = snapshot(released=1)
        result = decode_transcript(self.transcript(data))
        self.assertEqual(result['raw_words'], list(struct.unpack('<8I', data)))
        self.assertIsNone(result['plausible_free_bytes'])

    def test_empty_and_full(self):
        self.assertEqual(decode(snapshot())['plausible_free_bytes'], 512)
        self.assertEqual(decode(snapshot(reserved=512, published=512))['plausible_free_bytes'], 0)

    def test_dispatched_bytes_are_not_free(self):
        result = decode(snapshot(dispatched=408, reserved=408, published=408))
        self.assertEqual(result['queued_bytes_raw'], 0)
        self.assertEqual(result['in_flight_bytes_raw'], 408)
        self.assertEqual(result['plausible_free_bytes'], 104)
        completed = decode(snapshot(dispatched=408, released=408, reserved=408, published=408))
        self.assertEqual(completed['plausible_free_bytes'], 512)
        self.assertFalse(completed['submission_authorized'])

    def test_counter_wrap(self):
        result = decode(snapshot(dispatched=0xFFFFFFF0, released=0xFFFFFFE0,
                                 reserved=0x30, published=0x20))
        self.assertEqual(result['in_flight_bytes_raw'], 16)
        self.assertEqual(result['queued_bytes_raw'], 48)
        self.assertEqual(result['unpublished_bytes_raw'], 16)
        self.assertEqual(result['plausible_free_bytes'], 432)

    def test_inconsistent_or_wrong_geometry_is_not_capacity(self):
        base = list(struct.unpack('<8I', snapshot()))
        for index, value in ((0, STORAGE + 4), (1, 128), (2, 512), (3, 1),
                             (4, 1), (5, 1), (6, 513), (7, 1)):
            changed = base.copy()
            changed[index] = value
            result = decode(struct.pack('<8I', *changed))
            self.assertIsNone(result['plausible_free_bytes'])
            self.assertEqual(result['raw_words'], changed)
            self.assertFalse(result['atomic'])

    def test_exact_length(self):
        for length in (0, 31, 33, 40, 64):
            with self.assertRaises(ValueError):
                decode(bytes(length))


if __name__ == '__main__':
    unittest.main()
