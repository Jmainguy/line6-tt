from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location(
    "write_replacement_card", ROOT / "tools" / "write_replacement_card.py"
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ReplacementCardTests(unittest.TestCase):
    def test_full_readback_includes_zero_tail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "image.bin"
            target = Path(directory) / "target.bin"
            payload = bytes(range(256)) * 37
            source.write_bytes(payload)
            target.write_bytes(payload + bytes(1234))
            result = MODULE.verify_entire_target(source, target, target.stat().st_size)
            self.assertEqual(result["bytes"], len(payload) + 1234)
            self.assertEqual(result["zero_tail"], 1234)

    def test_full_readback_rejects_prefix_and_tail_changes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "image.bin"
            target = Path(directory) / "target.bin"
            source.write_bytes(b"image")
            target.write_bytes(b"imAge" + bytes(10))
            with self.assertRaisesRegex(RuntimeError, "mismatch"):
                MODULE.verify_entire_target(source, target, target.stat().st_size)
            target.write_bytes(b"image" + bytes(9) + b"x")
            with self.assertRaisesRegex(RuntimeError, "nonzero"):
                MODULE.verify_entire_target(source, target, target.stat().st_size)

    def test_hash_regular_rejects_non_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "regular"):
                MODULE.hash_regular(Path(directory))


if __name__ == "__main__":
    unittest.main()
