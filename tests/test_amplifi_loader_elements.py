from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from amplifi_loader_elements import parse_primary_elements  # noqa: E402


class LoaderElementTests(unittest.TestCase):
    def image(self, image_id: int) -> bytes:
        return Path(
            f"evidence/derived/versions/2.61.00/l6ia/image-{image_id:02d}-decoded.bin"
        ).read_bytes()

    def test_image_zero_exact_element_chain(self) -> None:
        elements = parse_primary_elements(self.image(0))
        self.assertEqual(
            [(e.descriptor_offset, e.length, e.destination, e.next_offset) for e in elements],
            [
                (0x34, 0xDC3C, 0x10008EE0, 0xDC7C),
                (0xDC7C, 0x9930, 0x10080000, 0x175B8),
                (0x175B8, 0x843, 0x20001860, 0x17E07),
            ],
        )
        self.assertEqual(elements[0].file_offset_for_runtime(0x1000B97C), 0x2ADC)

    def test_images_two_and_three_have_two_resident_elements(self) -> None:
        expected = {
            2: [(0x10007500, 0xAA00), (0x10080000, 0x77A0)],
            3: [(0x10007500, 0xA9F0), (0x10080000, 0x77A0)],
        }
        for image_id, pairs in expected.items():
            elements = parse_primary_elements(self.image(image_id))
            self.assertEqual([(e.destination, e.length) for e in elements], pairs)

    def test_chain_corruption_is_rejected_after_crc_refresh(self) -> None:
        from amplifi_firmware import refresh_checksums

        image = bytearray(self.image(0))
        struct.pack_into("<I", image, 0x3C, 0xDC80)
        image = bytearray(refresh_checksums(bytes(image)))
        with self.assertRaisesRegex(ValueError, "not contiguous"):
            parse_primary_elements(bytes(image))


if __name__ == "__main__":
    unittest.main()
