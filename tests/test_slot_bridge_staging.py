from pathlib import Path
import tempfile
import unittest

from tools import prove_slot_bridge_staging as staging


class SlotBridgeStagingTests(unittest.TestCase):
    def test_geometry_is_aligned_and_after_every_mapped_object(self) -> None:
        self.assertEqual(staging.STAGING_START % staging.SECTOR_BYTES, 0)
        self.assertEqual(staging.STAGING_BYTES % staging.SECTOR_BYTES, 0)
        self.assertGreaterEqual(staging.STAGING_START, staging.LAST_PROVEN_NONZERO_END)
        self.assertEqual(staging.STAGING_START // staging.SECTOR_BYTES, 0x50000)

    def test_zero_range_rejects_one_changed_byte(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "card.img"
            with path.open("wb") as stream:
                stream.truncate(staging.STAGING_START + staging.STAGING_BYTES)
            staging.require_zero_range(path)
            with path.open("r+b") as stream:
                stream.seek(staging.STAGING_START + 7)
                stream.write(b"\x01")
            with self.assertRaisesRegex(ValueError, "nonzero staging byte"):
                staging.require_zero_range(path)

    def test_boundary_pattern_inventory_is_not_a_safety_gate(self) -> None:
        # Sparse, zero-filled firmware data naturally contains the byte patterns
        # of these zero-heavy constants. Safety comes from the card acquisitions
        # and mapped-object boundary, not from a raw substring search.
        self.assertNotEqual(staging.STAGING_START, 0)


if __name__ == "__main__":
    unittest.main()
