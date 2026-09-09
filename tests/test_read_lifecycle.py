import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReadLifecycleTests(unittest.TestCase):
    def test_actual_c_lifecycle(self):
        with tempfile.TemporaryDirectory(prefix='tt-read-lifecycle-') as directory:
            binary = Path(directory) / 'test'
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I', str(ROOT / 'firmware'),
                            str(ROOT / 'tests/read_lifecycle_test.c'), '-o', str(binary)],
                           check=True)
            subprocess.run([str(binary)], check=True, timeout=5)
