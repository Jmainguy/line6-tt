from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_usb_editor_firmware import (  # noqa: E402
    EDITOR_TARGET,
    IMAGE0_OFFSET,
    STOCK_TARGET,
    build,
    decoded_archive,
)
from l6ia_inventory import Archive, reverse_words  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


class UsbEditorFirmwareTests(unittest.TestCase):
    def test_editor_patch_is_one_aligned_thumb_target(self) -> None:
        self.assertEqual(IMAGE0_OFFSET, 0x175A4)
        self.assertEqual(len(STOCK_TARGET), len(EDITOR_TARGET))
        self.assertEqual(int.from_bytes(STOCK_TARGET, "little"), 0x14010DED)
        self.assertEqual(int.from_bytes(EDITOR_TARGET, "little"), 0x140109DD)

    def test_complete_build_changes_only_image_zero_target_and_crcs(self) -> None:
        stock = (ROOT / "evidence/incoming/ToneMatchDesktop_v2_61_00.tmf").read_bytes()
        patched, manifest = build(stock)
        stock_archive = Archive.parse(decoded_archive(stock))
        patched_archive = Archive.parse(decoded_archive(patched))

        self.assertEqual(len(stock_archive.images), len(patched_archive.images))
        for image_id in range(1, len(stock_archive.images)):
            self.assertEqual(
                stock_archive.images[image_id].decoded_sha256,
                patched_archive.images[image_id].decoded_sha256,
            )

        def decoded_image(archive_data: bytes, image_id: int) -> bytes:
            archive = Archive.parse(archive_data)
            image = archive.images[image_id]
            wire = archive_data[
                image.payload_offset : image.payload_offset + image.payload_length
            ]
            return reverse_words(wire)

        before = decoded_image(decoded_archive(stock), 0)
        after = decoded_image(decoded_archive(patched), 0)
        differences = [index for index, pair in enumerate(zip(before, after)) if pair[0] != pair[1]]
        self.assertEqual(differences, [8, 9, 10, 11, IMAGE0_OFFSET, IMAGE0_OFFSET + 1])
        self.assertEqual(after[IMAGE0_OFFSET : IMAGE0_OFFSET + 4], EDITOR_TARGET)
        self.assertFalse(manifest["recovery_image_modified"])
        self.assertFalse(manifest["audio_or_dsp_code_modified"])


if __name__ == "__main__":
    unittest.main()
