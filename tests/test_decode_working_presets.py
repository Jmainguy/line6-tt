import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from decode_working_presets import analyze, annotate, hierarchy, verify_crc_table, verify_directories, STORE_OFFSET, STORE_SIZE
from decode_saved_symbol_map import read_saved_map


class WorkingPresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'evidence/acquisitions/tt-original-pass1.img'
        cls.mapping = read_saved_map(path, (ROOT / 'evidence/derived/l6ia/image-05-decoded.bin').read_bytes())
        with path.open('rb') as source:
            source.seek(STORE_OFFSET)
            cls.store = source.read(STORE_SIZE)

    def test_real_streams_and_symbols(self):
        report = analyze(self.store, self.mapping)
        self.assertEqual(len(report['presets']), 100)
        self.assertEqual(sum(len(p['records']) for p in report['presets']), 12708)
        self.assertFalse(report['current_device_state'])
        self.assertTrue(report['directory_crc_verified'])
        self.assertTrue(report['nesting_validated'])
        for preset in report['presets']:
            for record in preset['records']:
                for key in ('property_symbol', 'value_symbol'):
                    if key in record:
                        self.assertIsNotNone(record[key]['runtime_id'])
        names = {r['property_symbol']['name'] for r in report['presets'][0]['records']
                 if 'property_symbol' in r}
        self.assertTrue({'CabEnableState', 'GateEnableState', 'FX1EnableState'} <= names)
        amp = next(o for o in report['presets'][0]['objects'] if o['path'][-1] == 'Amp')
        self.assertEqual(amp['path'], ['GuitarProc', 'Amp'])
        self.assertEqual(amp['models'][0]['name'], 'BritGainJ800')

    @staticmethod
    def repair_directory(data):
        struct.pack_into('<I', data, 0, zlib.crc32(data[4:1020]))
        data[1024:2048] = data[:1024]

    def test_directory_bounds_and_overlap(self):
        for sector, size in ((0, 10), (1024, 10), (4, 4097)):
            damaged = bytearray(self.store)
            struct.pack_into('<II', damaged, 84, sector, size)
            self.repair_directory(damaged)
            with self.assertRaises(ValueError):
                analyze(damaged, self.mapping)
        damaged = bytearray(self.store)
        damaged[92:100] = damaged[84:92]
        self.repair_directory(damaged)
        with self.assertRaises(ValueError, msg='overlap rejected'):
            analyze(damaged, self.mapping)

    def test_roles_do_not_map_local_metadata(self):
        rows = [dict(stored_key=0, tag=2, raw_u32=0),
                dict(stored_key=0x80000006, tag=2, raw_u32=1),
                dict(stored_key=0, tag=2, raw_u32=0)]
        result = annotate(rows, self.mapping['entries'])
        self.assertNotIn('property_symbol', result[0])
        self.assertIn('property_symbol', result[2])
        for bad in (rows[:-1], rows[:2] + [rows[1]],
                    [dict(stored_key=0, tag=7, raw_u32=9999)]):
            with self.assertRaises(ValueError):
                annotate(bad, self.mapping['entries'])

    def test_crc_table_and_directory_integrity(self):
        image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        verify_crc_table(image)
        with self.assertRaises(ValueError):
            verify_crc_table(image[:-1])
        for offset in (0, 84, 1024, 1108):
            damaged = bytearray(self.store)
            damaged[offset] ^= 1
            with self.assertRaisesRegex(ValueError, 'CRC'):
                verify_directories(damaged)
        damaged = bytearray(self.store)
        damaged[1108] ^= 1
        struct.pack_into('<I', damaged, 1024, zlib.crc32(damaged[1028:2044]))
        with self.assertRaisesRegex(ValueError, 'disagree'):
            verify_directories(damaged)

    def test_hierarchy_failures(self):
        rows = analyze(self.store, self.mapping)['presets'][0]['records']
        with self.assertRaisesRegex(ValueError, 'unfinished'):
            hierarchy(rows[:-1])
        with self.assertRaises(ValueError):
            hierarchy([dict(stored_key=0x80000004, tag=0)])
        with self.assertRaises(ValueError):
            hierarchy([dict(stored_key=0x80000005, tag=7)])
        with self.assertRaises(ValueError):
            hierarchy([dict(stored_key=0x80000006, tag=2, raw_u32=1)])
        start = next(r for r in rows if r['stored_key'] == 0x80000003)
        prefix = [dict(stored_key=0x80000000, tag=2, raw_u32=1),
                  dict(stored_key=0x80000001, tag=2, raw_u32=1196708436)]
        with self.assertRaisesRegex(ValueError, 'depth'):
            hierarchy(prefix + [start] * 17)
