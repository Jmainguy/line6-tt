import unittest

from tools.amplifi_usb import format_tonematch_version


class UsbControlTests(unittest.TestCase):
    def test_formats_live_tt_version(self):
        self.assertEqual(format_tonematch_version(0x02610000), "2.61")


if __name__ == "__main__":
    unittest.main()
