from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from tools.sharc_control_bus_inventory import STOCK_SHA256, inventory


ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "evidence/derived/l6ia/image-04-decoded.bin"


class SharcControlBusInventoryTests(unittest.TestCase):
    def test_stock_inventory_is_pinned_and_internally_consistent(self):
        report = inventory(IMAGE.read_bytes())
        self.assertEqual(report["image_sha256"], STOCK_SHA256)
        self.assertEqual(
            sum(report["direct_counts"].values()), len(report["direct_accesses"])
        )
        self.assertEqual(
            sum(report["constructor_counts"].values()),
            len(report["exact_address_constructors"]),
        )
        self.assertTrue(all(entry["register_name"] for entry in report["direct_accesses"]))

    def test_spi_a_direct_accesses_are_control_and_dma_only(self):
        report = inventory(IMAGE.read_bytes())
        spi_a_names = {
            entry["register_name"]
            for entry in report["direct_accesses"]
            if not entry["register_name"].endswith("B")
        }
        self.assertEqual(report["direct_counts"]["SPI-A"], 10)
        self.assertEqual(report["constructor_counts"]["SPI-A"], 2)
        self.assertEqual(
            spi_a_names,
            {"IISPI", "IMSPI", "CSPI", "CPSPI", "SPIDMAC", "SPICTL"},
        )
        self.assertTrue(
            spi_a_names.isdisjoint(
                {"TXSPI", "RXSPI", "RXSPI_SHADOW", "SPIBAUD", "SPIFLG", "SPISTAT"}
            )
        )

    def test_nonstock_image_is_rejected(self):
        changed = bytearray(IMAGE.read_bytes())
        changed[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "exact stock"):
            inventory(bytes(changed))


if __name__ == "__main__":
    unittest.main()
