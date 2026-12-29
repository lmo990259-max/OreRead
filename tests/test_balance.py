"""Only synthetic fixtures. Run from the repository root with unittest discover."""
from pathlib import Path
import io
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from balance import check

DEMO = (ROOT / "examples/copper.csv").read_text(encoding="utf-8-sig")


class BalanceTests(unittest.TestCase):
    def test_copper_and_grams_per_tonne(self):
        for text in (DEMO, DEMO.replace("Cu,%", "Au,g/t")):
            result = check(io.StringIO(text))
            self.assertEqual(result["warnings"], [])
            self.assertEqual(result["products"][0]["calculated_pct"], "80.0000")
            self.assertEqual(result["weighted_feed_grade"], "1.2000")

    def test_missing_recovery_is_not_zero(self):
        result = check(io.StringIO(DEMO.replace("80.00", "")))
        self.assertIsNone(result["reported_sum_pct"])
        self.assertIsNone(result["products"][0]["reported_pct"])
        self.assertTrue(result["warnings"])

    def test_bad_yield_and_bad_recovery(self):
        for old, new in (("96.00", "95.00"), ("80.00", "70.00"), ("24.00", "2.40")):
            with self.subTest(old=old):
                self.assertTrue(check(io.StringIO(DEMO.replace(old, new)))["warnings"])

    def test_wrong_assignment_even_when_sum_matches(self):
        text = DEMO.replace("80.00", "79.00").replace("20.00", "21.00")
        self.assertTrue(check(io.StringIO(text))["warnings"])

    def test_mixed_groups(self):
        for old, new in (("A,", "B,"), ("闭路全流程", "精选"), ("Cu", "Au"),
                         ("%,", "g/t,"), ("1.20", "1.50"), ("铜精矿", "尾矿")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(io.StringIO(DEMO.replace(old, new, 1)))

    def test_invalid_input(self):
        for old, new in (("4.00,", "-1,"), ("24.00", ""), ("24.00", "NaN"),
                         ("24.00", "101"), ("24.00", "Infinity"), ("1.20", "0"),
                         ("尾矿", "合计"), ("Cu", ""), ("%", "mg/L"), ("20.00", "110"),
                         ("80.00", "80.00,extra"), ("test,", "wrong,")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(io.StringIO(DEMO.replace(old, new)))

    def test_empty_or_incomplete_table(self):
        for text in ("", DEMO.splitlines()[0], "\n".join(DEMO.splitlines()[:2])):
            with self.assertRaises(ValueError):
                check(io.StringIO(text))


if __name__ == "__main__":
    unittest.main()
