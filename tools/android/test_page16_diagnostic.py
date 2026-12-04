import unittest
from run_page16_diagnostic import check_target

class PageGateTest(unittest.TestCase):
    def test_real_page_required(self):
        for value in ("4096", "", "16384 bytes", "PAGE_SIZE=16384"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                check_target(value, "arm64-v8a")

    def test_abi_is_explicit(self):
        for abi in ("arm64-v8a", "x86_64"):
            check_target("16384\n", abi)
        with self.assertRaises(ValueError):
            check_target("16384", "armeabi-v7a")

if __name__ == "__main__":
    unittest.main()
