import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_usb_memory_firmware import IMAGE0_OFFSET, STOCK_IMAGE0, apply_exact, build, decoded_archive
from l6ia_inventory import Archive, reverse_words


class BuildUsbMemoryFirmwareTests(unittest.TestCase):
    def test_exact_patch_rejects_wrong_input(self):
        with self.assertRaisesRegex(ValueError, "stock bytes"):
            apply_exact(bytes(64), 4, STOCK_IMAGE0, bytes(16))

    def test_exact_patch_is_same_size_and_bounded(self):
        source = b"A" * IMAGE0_OFFSET + STOCK_IMAGE0 + b"B" * 8
        replacement = bytes(range(16))
        patched = apply_exact(source, IMAGE0_OFFSET, STOCK_IMAGE0, replacement)
        self.assertEqual(len(patched), len(source))
        self.assertEqual(patched[:IMAGE0_OFFSET], source[:IMAGE0_OFFSET])
        self.assertEqual(patched[IMAGE0_OFFSET : IMAGE0_OFFSET + 16], replacement)
        self.assertEqual(patched[-8:], b"B" * 8)

    def test_patch_offset_is_the_request_one_copy_block(self):
        self.assertEqual(IMAGE0_OFFSET, 0x2AEC)

    def test_pinned_complete_monitor_changes_only_image_zero_patch_and_crcs(self):
        stock = (ROOT / "evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").read_bytes()
        trampoline = (ROOT / "evidence/derived/custom-firmware/build/usb_memory_read_trampoline.bin").read_bytes()
        patched, manifest = build(stock, trampoline)
        pinned = (ROOT / "evidence/derived/custom-firmware/ToneMatchDesktop_v2_61_00_usb_read.tmf").read_bytes()
        self.assertEqual(patched, pinned)
        self.assertFalse(manifest["writes_enabled"])

        stock_data = decoded_archive(stock)
        patched_data = decoded_archive(patched)
        stock_archive = Archive.parse(stock_data)
        patched_archive = Archive.parse(patched_data)
        for image_id in range(1, len(stock_archive.images)):
            self.assertEqual(stock_archive.images[image_id].decoded_sha256, patched_archive.images[image_id].decoded_sha256)

        def image_zero(data, archive):
            image = archive.images[0]
            return reverse_words(data[image.payload_offset : image.payload_offset + image.payload_length])

        before = image_zero(stock_data, stock_archive)
        after = image_zero(patched_data, patched_archive)
        differences = [index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1]]
        allowed = set(range(8, 12)) | set(range(IMAGE0_OFFSET, IMAGE0_OFFSET + 16))
        self.assertTrue(set(differences) <= allowed)
        self.assertEqual(after[IMAGE0_OFFSET : IMAGE0_OFFSET + 16], trampoline)


if __name__ == "__main__":
    unittest.main()
