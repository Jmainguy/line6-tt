import tempfile
import unittest
from pathlib import Path

from tools.acquire_microsd import hash_file, verify


class AcquireMicrosdTests(unittest.TestCase):
    def test_verify_accepts_identical_images(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "a.img"
            second = Path(directory) / "b.img"
            payload = bytes(range(256)) * 1000
            first.write_bytes(payload)
            second.write_bytes(payload)
            result = verify(first, second)
            self.assertEqual(result["bytes"], len(payload))
            self.assertEqual(result, hash_file(first))

    def test_verify_rejects_same_size_difference(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "a.img"
            second = Path(directory) / "b.img"
            first.write_bytes(b"a" * 4096)
            second.write_bytes(b"a" * 4095 + b"b")
            with self.assertRaisesRegex(RuntimeError, "acquisitions differ"):
                verify(first, second)

    def test_verify_rejects_non_regular_source(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "not a regular file"):
                hash_file(Path(directory))


if __name__ == "__main__":
    unittest.main()
