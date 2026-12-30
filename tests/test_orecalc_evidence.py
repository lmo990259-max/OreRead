"""Rounding ranges use reported text precision, never an inferred statistical error."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from orecalc.engine import calculate
from orecalc.demo import export

CASES = json.loads((Path(__file__).resolve().parents[1] / "examples/cases.json").read_text("utf8"))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.x = copy.deepcopy(CASES["check_oreread_row"])
        self.x.pop("same_grade_unit")
        self.row = self.x["row"]
        self.row["grade_unit"] = "%"
        self.m = self.row["metrics"]

    def check(self):
        return calculate("check_oreread_row", self.x)

    def test_row_unit_and_locator(self):
        r = self.check()
        self.assertEqual(r["status"], "review")
        self.assertEqual(r["provenance.json"]["inputs"]["feed_grade"]["unit"], "%")
        self.assertEqual(r["provenance.json"]["context"]["id"], "demo-1")

    def test_invalid_grade_basis(self):
        for u in ["mg/L", "oz/t", "ppm?", "kg/t"]:
            self.row["grade_unit"] = u
            self.assertEqual(self.check()["status"], "insufficient")

    def test_non_physical_input(self):
        self.m["grade"] = "120"
        self.assertEqual(self.check()["status"], "insufficient")
        self.row["grade_unit"] = "g/t"
        self.assertTrue(self.check()["result"])

    def test_reject_conflicting_units(self):
        self.row["feed_grade_unit"] = "g/t"
        self.x["same_grade_unit"] = True
        self.assertEqual(self.check()["status"], "insufficient")

    def test_rounding_can_cover_difference(self):
        self.m.update(feed_grade="1.0", grade="3.0", yield_pct="20.0", recovery_pct="62.0")
        r = self.check()["result"]
        self.assertTrue(r["rounding"]["compatible"])
        self.assertLess(r["rounding"]["low_pct"], 60)
        self.assertGreater(r["rounding"]["high_pct"], 62)
        self.assertAlmostEqual(r["difference_pp"], -2)

    def test_precision_of_trailing_zeros(self):
        self.m.update(feed_grade="1.000", grade="3.000", yield_pct="20.000", recovery_pct="62.000")
        r = self.check()["result"]
        self.assertFalse(r["rounding"]["compatible"])

    def test_no_precision_invention(self):
        self.m["feed_grade"] = 2.0
        self.assertIsNone(self.check()["result"]["rounding"])

    def test_missing_field_names(self):
        self.m.pop("grade")
        self.m.pop("yield_pct")
        r = self.check()
        self.assertEqual(r["result"], {})
        self.assertTrue({"yield_pct", "grade"} <= set(r["confidence.json"]["low_confidence"]))

    def test_multiple_rows_never_join(self):
        self.m.pop("feed_grade")
        self.row["other_row"] = {"feed_grade": 2}
        self.assertEqual(self.check()["status"], "insufficient")

    def test_explicit_override_never_ignored(self):
        self.x["same_grade_unit"] = False
        self.assertEqual(self.check()["status"], "insufficient")

    def test_no_missing_or_overwritten_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "demo"
            export(folder)
            self.assertEqual(len(list(folder.glob("*/*"))), 4 * len(CASES))
            with self.assertRaises(FileExistsError):
                export(folder)

    def test_closed_synthetic_trials(self):
        for pct in [0.1, 2.0, 9, 25.0]:
            for y in [1, 9, 15, 40, 90]:
                x = copy.deepcopy(CASES["metal_balance"])
                x["feed_grade"]["value"] = pct
                g1 = 1.05*pct
                g2 = (100*pct-y*g1)/(100-y)
                for p, yy, g in zip(x["products"], [y, 100-y], [g1, g2]):
                    p["yield_pct"]["value"] = yy
                    p["grade"].update(value=g*10000, unit="mg/kg")
                    p.pop("reported", None)
                r = calculate("metal_balance", x)
                self.assertAlmostEqual(r["result"]["metal_gap_pp"], 0)
                self.assertFalse(r["warnings"])
