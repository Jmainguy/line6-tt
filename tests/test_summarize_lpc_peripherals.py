import unittest

from tools.summarize_lpc_peripherals import classify, summarize


class PeripheralSummaryTests(unittest.TestCase):
    def test_authoritative_boundary_classification(self) -> None:
        self.assertEqual(classify(0x400A0000), "MCPWM")
        self.assertEqual(classify(0x400A0FFF), "MCPWM")
        self.assertEqual(classify(0x400A1000), "I2C0")
        self.assertEqual(classify(0x400A1FFF), "I2C0")
        self.assertEqual(classify(0x400A2000), "I2S0")
        self.assertEqual(classify(0x400A2FFF), "I2S0")
        self.assertEqual(classify(0x400A3000), "I2S1")
        self.assertEqual(classify(0x40004020), "SDMMC")
        self.assertIsNone(classify(0x50000000))

    def test_reference_counts_and_functions(self) -> None:
        result = summarize(
            "to=400a2000 from=1000f3ec type=READ instruction=ldr function=FUN_a\n"
            "to=400a2004 from=1000f400 type=WRITE instruction=str function=FUN_a\n"
            "===== FUNCTION\n"
            "to=400a2008 from=1000f404 type=READ instruction=ldr function=FUN_b\n"
        )
        item = result["peripherals"]["I2S0"]
        self.assertEqual((item["references"], item["reads"], item["writes"]), (2, 1, 1))
        self.assertEqual(item["functions"], ["FUN_a"])


if __name__ == "__main__":
    unittest.main()
