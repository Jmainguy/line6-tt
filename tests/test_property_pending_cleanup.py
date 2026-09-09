"""Static regression for the recovered cleanup, not a firmware emulator."""
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from amplifi_loader_elements import parse_primary_elements
from analyze_ssp1_framing import STOCK_SHA


def cleanup_model(head, links, target):
    """Translate only the recovered unlink decisions; do not simulate free."""
    previous = current = head
    while current is not None:
        if current == target:
            successor = links[current]
            if current != previous or successor is not None:
                links[previous] = successor
            return head, current
        previous, current = current, links[current]
    return head, None


class PendingCleanupTests(unittest.TestCase):
    def test_callback_pool_and_head_removal_instructions(self):
        image = (ROOT / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), STOCK_SHA)
        elements = parse_primary_elements(image)
        for address, expected in (
                (0x100821f4, '2823142102220093'),
                (0x10014464, 'a6f10808'),
                (0x1001446e, 'b8fbf3f8'),
                (0x10082f50, '0022c4f84c22'),
                (0x10082f58, '1a690a61')):
            raw = bytes.fromhex(expected)
            element = next(e for e in elements if e.destination <= address
                           and address + len(raw) <= e.runtime_end)
            offset = element.file_offset_for_runtime(address)
            self.assertEqual(image[offset:offset + len(raw)], raw)
        self.assertEqual((0x28 - 8) // 0x14, 1)

    def test_pinned_unlink_instructions(self):
        image = (ROOT / "evidence/derived/l6ia/image-00-decoded.bin").read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), STOCK_SHA)
        elements = parse_primary_elements(image)
        for address, expected in (
                (0x1008242e, "d4f8f8331a46"),  # current=head; previous=current
                (0x1008243c, "9342596900d131b15161"),  # only previous.next updated
                (0x10082408, "c5f8f833")):  # normal collector updates context.head
            raw = bytes.fromhex(expected)
            element = next(e for e in elements if e.destination <= address
                           and address + len(raw) <= e.runtime_end)
            offset = element.file_offset_for_runtime(address)
            self.assertEqual(image[offset:offset + len(raw)], raw)

    def test_head_remains_released_node_in_model(self):
        for links in ({1: None}, {1: 2, 2: None}):
            head, released = cleanup_model(1, links, 1)
            self.assertEqual((head, released), (1, 1))

    def test_non_head_unlink_and_absent_target(self):
        links = {1: 2, 2: 3, 3: None}
        self.assertEqual(cleanup_model(1, links, 2), (1, 2))
        self.assertEqual(links[1], 3)
        self.assertEqual(cleanup_model(1, links, 3), (1, 3))
        self.assertIsNone(links[1])
        self.assertEqual(cleanup_model(1, links, 9), (1, None))
        self.assertEqual(cleanup_model(None, {}, 1), (None, None))
