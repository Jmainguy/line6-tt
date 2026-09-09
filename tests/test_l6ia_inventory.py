import struct
import unittest
import zlib

from tools.l6ia_inventory import (
    Archive,
    IMAGE_INNER_MAGIC,
    replace_decoded_image,
    replace_decoded_image_resized,
    reverse_words,
)


def fixture(payload: bytes = b"abcd") -> bytes:
    decoded = reverse_words(payload)
    prefix = b"L6IA" + struct.pack(">IIIII", 2, 1, 1, 0x40, 1)
    fields = struct.pack(
        ">13I",
        0,
        0x02610000,
        2,
        4,
        (0x200 + len(payload)) // 4,
        1,
        2,
        3,
        0,
        IMAGE_INNER_MAGIC,
        0x02610000,
        zlib.crc32(decoded),
        len(payload),
    )
    return prefix + fields + bytes(0x200 - (len(fields) - 0x24)) + payload


class L6IAInventoryTests(unittest.TestCase):
    def test_reverse_words_is_involution(self):
        self.assertEqual(reverse_words(reverse_words(b"abcdefgh")), b"abcdefgh")

    def test_parse_one_image(self):
        archive = Archive.parse(fixture())
        self.assertEqual(archive.image_count, 1)
        image = archive.images[0]
        self.assertEqual(image.payload_length, 4)
        self.assertEqual(image.firmware_version, 0x02610000)
        self.assertEqual(image.image_type, 2)
        self.assertEqual(image.target, 4)
        self.assertEqual(image.stored_elements, 0x81)
        self.assertEqual(image.compatibility_version, 0x02610000)

    def test_corrupt_payload_is_rejected(self):
        data = bytearray(fixture())
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "CRC mismatch"):
            Archive.parse(bytes(data))

    def test_noop_replacement_is_byte_identical(self):
        data = fixture(b"abcdefgh")
        decoded = reverse_words(data[-8:])
        self.assertEqual(replace_decoded_image(data, 0, decoded), data)

    def test_replacement_refreshes_crc_and_preserves_metadata(self):
        data = fixture(b"abcdefgh")
        replacement = b"ABCDEFGH"
        updated = replace_decoded_image(data, 0, replacement)
        image = Archive.parse(updated).images[0]
        self.assertEqual(reverse_words(updated[image.payload_offset:]), replacement)
        self.assertEqual(data[:image.record_offset + 44], updated[:image.record_offset + 44])

    def test_resized_replacement_updates_only_selected_record(self):
        first = fixture(b"abcdefgh")
        second = bytearray(fixture(b"ijklmnop"))
        struct.pack_into(">I", second, 0x18, 1)
        combined = bytearray(first + second[0x18:])
        struct.pack_into(">I", combined, 0x14, 2)
        original = Archive.parse(bytes(combined))
        second_decoded = reverse_words(
            bytes(combined)[
                original.images[1].payload_offset :
                original.images[1].payload_offset + original.images[1].payload_length
            ]
        )

        updated = replace_decoded_image_resized(bytes(combined), 0, b"ABCDEFGHIJKLMNOP")
        parsed = Archive.parse(updated)
        self.assertEqual(parsed.images[0].payload_length, 16)
        self.assertEqual(parsed.images[0].stored_elements, (0x200 + 16) // 4)
        self.assertEqual(parsed.images[1].payload_length, 8)
        self.assertEqual(
            reverse_words(
                updated[
                    parsed.images[1].payload_offset :
                    parsed.images[1].payload_offset + parsed.images[1].payload_length
                ]
            ),
            second_decoded,
        )

    def test_resized_replacement_rejects_non_word_length(self):
        with self.assertRaisesRegex(ValueError, "divisible by four"):
            replace_decoded_image_resized(fixture(), 0, b"abc")


if __name__ == "__main__":
    unittest.main()
