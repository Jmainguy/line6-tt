import sys
import struct
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from property_cache_layout import analyze
from decode_pending_snapshot import decode


class PendingSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        cls.pool = next(p for p in analyze(cls.image)['pools'] if p['name'] == 'pending')

    def fixture(self, count=15):
        data = bytearray(self.pool['storage_size'])
        addresses = self.pool['record_addresses']
        for i in range(count):
            struct.pack_into('<6I', data, addresses[i]-self.pool['storage'],
                0, i+1, 0xffffffff, i%2, 1, addresses[i+1] if i+1<count else 0)
        return data

    def test_corrected_geometry_and_complete_list(self):
        self.assertEqual(self.pool['initial_count'], 15)
        head = self.pool['first_record']
        self.assertEqual(head-self.pool['storage'], 8)
        report = decode(self.image, head, self.fixture())
        self.assertEqual(len(report['records']), 15)
        self.assertTrue(all(r['completion']=='unknown' for r in report['records']))
        self.assertEqual(decode(self.image, 0, self.fixture())['records'], [])

    def test_rejects_links_not_aligned_to_real_slots(self):
        for head in [self.pool['storage'], self.pool['first_record']+4,
                     self.pool['records_end_exclusive'], 0xffffffff]:
            with self.assertRaises(ValueError): decode(self.image, head, self.fixture())

    def test_rejects_cycle_duplicate_id_and_bad_notification(self):
        for offset, value in [(8+20, self.pool['first_record']), (8+24+4, 1),
                              (8+4, 0), (8+4, 0xffffffff), (8+12, 2), (8+16, 0)]:
            data = self.fixture()
            struct.pack_into('<I', data, offset, value)
            with self.assertRaises(ValueError): decode(self.image, self.pool['first_record'], data)

    def test_rejects_wrong_copy_size_and_unpinned_firmware(self):
        with self.assertRaises(ValueError): decode(self.image, 0, self.fixture()[:-1])
        with self.assertRaises(ValueError): decode(b'bad', 0, self.fixture())


if __name__ == '__main__': unittest.main()
