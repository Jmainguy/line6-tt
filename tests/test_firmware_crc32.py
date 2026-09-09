"""Independent zlib oracle for the shared firmware CRC implementation."""
import ctypes
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
MASK = 0xFFFFFFFF


class FirmwareCrcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='tt-crc-test-')
        cls.addClassCleanup(cls.temporary.cleanup)
        library = Path(cls.temporary.name) / 'crc.so'
        subprocess.run(['clang', '-std=c17', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-shared', '-fPIC', str(ROOT / 'firmware/tt-crc32.c'),
                        '-o', str(library)], check=True)
        cls.library = ctypes.CDLL(str(library))
        cls.update = cls.library.tt_crc_update
        cls.update.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        cls.update.restype = ctypes.c_uint32

    def crc(self, data, finalized_seed=0):
        buffer = ctypes.create_string_buffer(data)
        return self.update(finalized_seed ^ MASK, buffer, len(data)) ^ MASK

    def test_standard_vectors(self):
        self.assertEqual(self.crc(b''), 0)
        self.assertEqual(self.crc(b'123456789'), 0xCBF43926)

    def test_lengths_and_seeds_against_zlib(self):
        rng = random.Random(0x56112603)
        for length in list(range(65)) + [127, 128, 255, 256, 511, 512, 513, 4096, 32768]:
            data = rng.randbytes(length)
            for seed in (0, 1, MASK, 0xDEADBEEF):
                with self.subTest(length=length, seed=seed):
                    self.assertEqual(self.crc(data, seed), zlib.crc32(data, seed))

    def test_incremental_sector_boundaries(self):
        data = random.Random(42).randbytes(1537)
        for block in (1, 4, 48, 64, 511, 512, 513):
            crc = 0
            for offset in range(0, len(data), block):
                crc = self.crc(data[offset:offset + block], crc)
            self.assertEqual(crc, zlib.crc32(data))


if __name__ == '__main__':
    unittest.main()
