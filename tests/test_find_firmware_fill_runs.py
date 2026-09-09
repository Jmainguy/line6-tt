import struct
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from amplifi_firmware import refresh_checksums  # noqa: E402
from find_firmware_fill_runs import find_runs  # noqa: E402


class FillRunTests(unittest.TestCase):
    def image(self):
        image = bytearray(0x180)
        struct.pack_into("<I", image, 0, 0x230B0C5E)
        struct.pack_into("<I", image, 4, 0x120)
        struct.pack_into("<I", image, 0x10, 2)
        struct.pack_into("<I", image, 0x18, 0x10000000)
        struct.pack_into("<I", image, 0x2C, 0x14010000)
        struct.pack_into('<III', image, 0x34, 0x60, 0x10008000, 0xA0)
        struct.pack_into('<III', image, 0xA0, 0x74, 0x20001860, 0x120)
        image[0x40:0x80] = b'\x11' * 0x40
        image[0xAC:0x100] = b'\x22' * 0x54
        image[0x120:0x140] = b'\x33' * 0x20
        image[0x140:0x180] = b'\xff' * 0x40
        return refresh_checksums(bytes(image))

    def test_maps_each_element_and_secondary_independently(self):
        runs = find_runs(self.image(), 0x20)
        self.assertEqual(
            [(run.region, run.runtime_start, run.size) for run in runs],
            [("secondary", 0x14010020, 0x40),
             ("primary_0", 0x10008040, 0x20),
             ("primary_1", 0x200018B4, 0x20)],
        )

    def test_every_run_maps_only_loaded_payload(self):
        from amplifi_loader_elements import parse_primary_elements
        image = self.image()
        elements = parse_primary_elements(image)
        for run in find_runs(image, 1):
            self.assertEqual(image[run.file_start:run.file_end], bytes([run.byte]) * run.size)
            if run.region.startswith('primary_'):
                element = elements[int(run.region.split('_')[1])]
                self.assertGreaterEqual(run.file_start, element.data_offset)
                self.assertLessEqual(run.file_end, element.data_end)
                self.assertEqual(element.file_offset_for_runtime(run.runtime_start), run.file_start)

    def test_rejects_bad_chain_and_minimum(self):
        for minimum in (0, -1):
            with self.assertRaises(ValueError):
                find_runs(self.image(), minimum)
        image = bytearray(self.image())
        struct.pack_into('<I', image, 0x3C, 0xA4)
        with self.assertRaises(ValueError):
            find_runs(refresh_checksums(bytes(image)))

    def test_stock_image_zero_inventory(self):
        import hashlib
        from analyze_ssp1_framing import STOCK_SHA
        root = Path(__file__).resolve().parents[1]
        image = (root / 'evidence/derived/l6ia/image-00-decoded.bin').read_bytes()
        self.assertEqual(hashlib.sha256(image).hexdigest(), STOCK_SHA)
        self.assertEqual(
            [(r.region, r.file_start, r.file_end, r.runtime_start, r.size)
             for r in find_runs(image, 64)],
            [('secondary', 0x19115, 0x192F0, 0x1401130D, 0x1DB)],
        )


if __name__ == "__main__":
    unittest.main()
