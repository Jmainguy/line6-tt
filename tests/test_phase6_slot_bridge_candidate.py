from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_phase6_slot_bridge_candidate import (  # noqa: E402
    build,
)


class Phase6SlotBridgeCandidateTests(unittest.TestCase):
    def test_candidate_protects_all_non_bridge_images(self) -> None:
        manifest = build()
        self.assertFalse(manifest["disproven_editor_route_patch_present"])
        self.assertTrue(manifest["secondary_payload_exact"])
        self.assertTrue(manifest["protected_images_1_through_9"])


if __name__ == "__main__":
    unittest.main()
