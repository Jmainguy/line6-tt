import struct
import unittest
import zlib

from tools.amplifi_firmware import HEADER_SIZE, MAGIC, refresh_checksums, validate_image


def fixture(primary=b"primary", secondary=b"secondary"):
    result = bytearray(HEADER_SIZE + len(primary) + len(secondary))
    struct.pack_into("<II", result, 0, MAGIC, HEADER_SIZE + len(primary))
    result[HEADER_SIZE:HEADER_SIZE + len(primary)] = primary
    result[HEADER_SIZE + len(primary):] = secondary
    return refresh_checksums(bytes(result))


class FirmwareImageTests(unittest.TestCase):
    def test_valid_and_noop_refresh(self):
        image = fixture()
        validate_image(image)
        self.assertEqual(refresh_checksums(image), image)

    def test_refresh_after_primary_and_secondary_changes(self):
        image = bytearray(fixture())
        image[HEADER_SIZE] ^= 1
        image[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "primary CRC"):
            validate_image(bytes(image))
        validate_image(refresh_checksums(bytes(image)))

    def test_rejects_bad_boundary(self):
        image = bytearray(fixture())
        struct.pack_into("<I", image, 4, len(image) + 1)
        with self.assertRaisesRegex(ValueError, "boundary"):
            refresh_checksums(bytes(image))


if __name__ == "__main__":
    unittest.main()
