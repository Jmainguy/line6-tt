from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from build_custom_card_image import decoded_archive  # noqa: E402
from l6ia_inventory import Archive, reverse_words  # noqa: E402
from amplifi_loader_elements import parse_primary_elements  # noqa: E402
from phase3_primary_tail_sd_slots import (  # noqa: E402
    CANDIDATE_HASHES,
    CANDIDATE_TMF,
    CANDIDATE_TMF_SHA256,
    STOCK_HASHES,
    STOCK_TMF,
    STOCK_TMF_SHA256,
)


class PrimaryTailCandidateTests(unittest.TestCase):
    def decoded_images(self, path: Path) -> list[bytes]:
        data = decoded_archive(path.read_bytes())
        archive = Archive.parse(data)
        return [
            reverse_words(data[image.payload_offset:image.payload_offset + image.payload_length])
            for image in archive.images
        ]

    def test_exact_layout_and_preservation(self) -> None:
        self.assertEqual(hashlib.sha256(STOCK_TMF.read_bytes()).hexdigest(), STOCK_TMF_SHA256)
        self.assertEqual(hashlib.sha256(CANDIDATE_TMF.read_bytes()).hexdigest(), CANDIDATE_TMF_SHA256)
        stock = self.decoded_images(STOCK_TMF)
        candidate = self.decoded_images(CANDIDATE_TMF)
        self.assertEqual(hashlib.sha256(candidate[0]).hexdigest(), CANDIDATE_HASHES[0])
        self.assertEqual(hashlib.sha256(stock[0]).hexdigest(), STOCK_HASHES[0])
        old_end = struct.unpack_from("<I", stock[0], 4)[0]
        new_end = struct.unpack_from("<I", candidate[0], 4)[0]
        payload = Path("evidence/derived/firmware/phase3/primary-tail-build/payload.bin").read_bytes()
        hook = Path("evidence/derived/firmware/phase3/primary-tail-build/hook.bin").read_bytes()
        self.assertEqual((old_end, new_end, len(payload)), (0x17E08, 0x1885C, 596))
        stock_elements = parse_primary_elements(stock[0])
        candidate_elements = parse_primary_elements(candidate[0])
        insertion = stock_elements[0].data_end
        self.assertEqual(candidate[0][insertion:insertion + 0x800], bytes(0x800))
        self.assertEqual(candidate[0][insertion + 0x800:insertion + 0x800 + len(payload)], payload)
        self.assertEqual(candidate[0][new_end:], stock[0][old_end:])
        self.assertEqual(candidate[0][0x2ADC:0x2AE0], hook)
        self.assertEqual(stock_elements[0].runtime_end, 0x10016B1C)
        self.assertEqual(candidate_elements[0].runtime_end, 0x10017570)
        self.assertEqual(candidate_elements[1].destination, stock_elements[1].destination)
        self.assertEqual(candidate_elements[2].destination, stock_elements[2].destination)
        self.assertEqual(
            candidate[0][candidate_elements[1].data_offset:candidate_elements[1].data_end],
            stock[0][stock_elements[1].data_offset:stock_elements[1].data_end],
        )
        self.assertEqual(
            candidate[0][candidate_elements[2].data_offset:candidate_elements[2].data_end],
            stock[0][stock_elements[2].data_offset:stock_elements[2].data_end],
        )
        self.assertEqual(candidate[1:], stock[1:])

    def test_elf_packages_every_executable_byte_within_sram(self) -> None:
        elf = "evidence/derived/firmware/phase3/primary-tail-build/monitor.elf"
        sections = subprocess.run(
            ["llvm-readelf", "-S", elf], check=True, text=True, capture_output=True
        ).stdout
        executable = [line for line in sections.splitlines() if " AX " in line]
        self.assertEqual(len(executable), 2)
        self.assertIn(".hook", executable[0])
        self.assertIn(".payload", executable[1])
        self.assertIn("1001731c", executable[1])
        self.assertIn("000254", executable[1])
        symbols = subprocess.run(
            ["llvm-readelf", "-s", elf], check=True, text=True, capture_output=True
        ).stdout
        self.assertIn("10017559", symbols)
        self.assertIn("copy_from_volatile", symbols)


if __name__ == "__main__":
    unittest.main()
