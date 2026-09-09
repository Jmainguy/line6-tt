import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from extract_bridge_backup import extract


class ExtractBridgeBackupTests(unittest.TestCase):
    def envelope(self):
        payload = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        return struct.pack('<4I', 0x56112603, 0x02610000,
                           zlib.crc32(payload), len(payload)) + bytes(496) + payload

    def test_exact_extraction_and_no_overwrite(self):
        data = self.envelope()
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory)/'backup', Path(directory)/'decoded'
            source.write_bytes(data)
            result = extract(source, output, hashlib.sha256(data).hexdigest())
            self.assertEqual(output.read_bytes(), data[512:])
            self.assertFalse(result['device_access'])
            with self.assertRaises(FileExistsError):
                extract(source, output, hashlib.sha256(data).hexdigest())
            self.assertEqual(source.read_bytes(), data)

    def test_wrong_hash_and_inner_corruption_fail_before_output(self):
        original = self.envelope()
        corrupt = bytearray(original)
        corrupt[-1] ^= 1
        # Correct outer CRC and SHA must not hide invalid inner firmware CRC.
        struct.pack_into('<I', corrupt, 8, zlib.crc32(corrupt[512:]))
        for data, confirmation in [(original, '0'*64),
                                   (bytes(corrupt), hashlib.sha256(corrupt).hexdigest())]:
            with tempfile.TemporaryDirectory() as directory:
                source, output = Path(directory)/'backup', Path(directory)/'decoded'
                source.write_bytes(data)
                with self.assertRaises(ValueError):
                    extract(source, output, confirmation)
                self.assertFalse(output.exists())
