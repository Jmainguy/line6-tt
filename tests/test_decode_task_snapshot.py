import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from decode_task_snapshot import decode, decode_transcript, layout


class TaskSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        cls.geometry = layout(cls.image)

    def table(self, count=2):
        rows = [[0] * 11 for _ in range(16)]
        for i in range(count):
            rows[i][4] = 1
            rows[i][2] = 0xDEADBEEF  # Kept raw, never dereferenced.
            rows[i][10] = self.geometry['base'] + 44 * (i + 1) if i + 1 < count else 0
        return rows

    def run_decode(self, rows, current=0):
        return decode(self.image, b''.join(struct.pack('<11I', *row) for row in rows),
                      self.geometry['base'], current)

    def test_geometry_and_full_bound(self):
        self.assertEqual(self.geometry['base'], 0x10007748)
        self.assertEqual(self.geometry['current_index_address'], 0x10007744)
        self.assertEqual(self.geometry['head_address'], 0x10000060)
        result = self.run_decode(self.table(16), 15)
        self.assertEqual(result['list_order'], list(range(16)))
        self.assertEqual(result['records'][0]['wait_pointer_raw'], 0xDEADBEEF)
        self.assertFalse(result['atomic'])
        self.assertFalse(result['task_creation_authorized'])

    def test_invalid_links_and_cycles(self):
        for pointer in (self.geometry['base'] + 1, self.geometry['base'] + 704,
                        self.geometry['base']):
            rows = self.table()
            rows[1][10] = pointer
            with self.assertRaises(ValueError):
                self.run_decode(rows)

    def test_idle_storage_is_reserved_but_not_in_snapshot(self):
        self.assertEqual(self.geometry['idle_record_address'], 0x10007A08)
        self.assertEqual(self.geometry['idle_record_size'], 44)
        self.assertEqual(self.geometry['idle_pointer_address'], 0x10000000)
        self.assertEqual(self.geometry['idle_entry_pointer'], 0x100091A7)
        self.assertEqual(self.geometry['idle_stack_address'], 0x10000010)
        self.assertEqual(self.geometry['idle_stack_size'], 80)
        self.assertFalse(self.geometry['idle_record_in_snapshot'])
        self.assertEqual(self.geometry['size'], 704)
        with self.assertRaises(ValueError):
            self.run_decode(self.table(), 16)

    def test_allocation_mismatch(self):
        for slot, flags in ((1, 0), (2, 1)):
            rows = self.table()
            rows[slot][4] = flags
            with self.assertRaises(ValueError):
                self.run_decode(rows)

    def test_bad_current_and_size(self):
        for index in (-1, 2, 16, 0xFFFFFFFF):
            with self.assertRaises(ValueError):
                self.run_decode(self.table(), index)
        with self.assertRaises(ValueError):
            decode(self.image, bytes(703), 0, 0)

    def test_source_pinning(self):
        with self.assertRaises(ValueError):
            layout(bytes(len(self.image)))

    def transcript(self):
        def raw(values):
            return '[' + ', '.join(f'{value:08x}' for value in values) + ']'
        metadata = raw([2, 0, self.geometry['base']])
        return '\n'.join(['atomic=false task_creation_authorized=false',
                          'metadata_before_raw=' + metadata]
                         + [f'task={i} raw=' + raw(row) for i, row in enumerate(self.table())]
                         + ['metadata_after_raw=' + metadata])

    def test_native_transcript(self):
        result = decode_transcript(self.image, self.transcript())
        self.assertTrue(result['metadata_equal'])
        self.assertEqual(result['decoded']['list_order'], [0, 1])
        self.assertFalse(result['atomic'])

    def test_transcript_rejects_missing_duplicate_and_extra_rows(self):
        lines = self.transcript().splitlines()
        bad_duplicate = lines.copy()
        bad_duplicate[3] = bad_duplicate[2]
        for malformed in (lines[:-1], lines + [lines[-1]], bad_duplicate):
            with self.assertRaises(ValueError):
                decode_transcript(self.image, '\n'.join(malformed))

    def test_transcript_retains_inconsistent_observation(self):
        text = self.transcript().replace('metadata_before_raw=[00000002, 00000000',
                                        'metadata_before_raw=[00000002, ffffffff')
        report = decode_transcript(self.image, text)
        self.assertFalse(report['metadata_equal'])
        self.assertIn('decode_error', report)
        self.assertEqual(len(report['raw_records']), 16)


if __name__ == '__main__':
    unittest.main()
