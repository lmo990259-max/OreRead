"""Synthetic cases only. Inputs are independent of development records."""
import copy
import json
from pathlib import Path
import unittest
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
EX = json.loads((ROOT / "examples" / "cases.json").read_text(encoding="utf8"))


class CalculationTests(unittest.TestCase):
    def setUp(self):
        self.x = copy.deepcopy(EX)

    def check(self, key):
        self.assertIsNotNone(importlib.util.find_spec("orecalc"), "OreCalc 尚未安装")
        from orecalc.engine import calculate
        return calculate(key, self.x[key])

    def invalid(self, key):
        with self.assertRaises(ValueError):
            self.check(key)

    def test_mixed_grades_and_closed_balance(self):
        r = self.check("metal_balance")["result"]
        self.assertAlmostEqual(r["products"][0]["recovery_pct"], 90)
        self.assertAlmostEqual(r["metal_gap_pp"], 0)
        self.assertAlmostEqual(r["mass_gap_pp"], 0)

    def test_incomplete_is_not_closed(self):
        x = self.x["metal_balance"]
        x["products"].pop()
        x["complete"] = False
        r = self.check("metal_balance")
        self.assertIsNone(r["result"]["mass_gap_pp"])
        self.assertTrue(r["warnings"])

    def test_missing_tails_and_reported_mismatch(self):
        x = self.x["metal_balance"]
        x["products"].pop()
        x["products"][0]["reported"]["value"] = 50
        self.assertGreaterEqual(len(self.check("metal_balance")["warnings"]), 3)

    def test_duplicate_stream(self):
        products = self.x["metal_balance"]["products"]
        products[1]["name"] = " 铜精矿 "
        self.invalid("metal_balance")

    def test_cross_experiment_guards(self):
        for k, value in [("analyte", "Zn"), ("stage", "扫选"), ("run", "B")]:
            with self.subTest(k=k):
                x = self.x["metal_balance"]["products"][0]["grade"]
                x[k] = value
                self.invalid("metal_balance")
                del x[k]

    def test_dry_residue(self):
        self.assertAlmostEqual(self.check("residue_leaching")["result"]["leaching_pct"], 80)

    def test_volume_correction(self):
        self.assertAlmostEqual(self.check("solution_decrease")["result"]["decrease_pct"], 80)

    def test_no_forced_clipping(self):
        self.x["solution_decrease"]["final_concentration"]["value"] = 3000
        r = self.check("solution_decrease")
        self.assertAlmostEqual(r["result"]["decrease_pct"], -20)
        self.assertTrue(r["warnings"])

    def test_purity_corrected_deposit(self):
        r = self.check("cathode_recovery")["result"]
        self.assertAlmostEqual(r["cathode_recovery_pct"], 80)
        self.assertAlmostEqual(r["target_mass_g"], 1.6)

    def test_charge_segments(self):
        r = self.check("current_efficiency")["result"]
        self.assertAlmostEqual(r["charge_C"], 5400)
        self.assertAlmostEqual(r["current_efficiency_pct"], 100 * 1.6 * 2 * 96485.33212 / (63.546 * 5400))

    def test_above_100_warning(self):
        self.x["current_efficiency"]["deposit"]["value"] = 3
        r = self.check("current_efficiency")
        self.assertGreater(r["result"]["current_efficiency_pct"], 100)
        self.assertTrue(r["warnings"])

    def test_energy_integrates_power(self):
        r = self.check("specific_energy")["result"]
        self.assertAlmostEqual(r["energy_kWh"], 0.005)
        self.assertAlmostEqual(r["specific_energy_kWh_kg"], 3.125)

    def test_bad_dimensions_and_ranges(self):
        for v, unit in [(0, "%"), (101, "%"), (True, "%"), (float("inf"), "%"),
                        (float("nan"), "%"), ("2", "%"), (2, "mg/L"), (2, "kg/t")]:
            with self.subTest(v=v, unit=unit):
                self.x["metal_balance"]["feed_grade"].update(value=v, unit=unit)
                self.invalid("metal_balance")

    def test_reject_ambiguous(self):
        for k, f, v in [("specific_energy", "segments", []), ("current_efficiency", "electrons", 1.5),
                        ("current_efficiency", "electrons", True), ("solution_decrease", "other", 2)]:
            with self.subTest(k=k, f=f):
                self.x[k][f] = v
                self.invalid(k)

    def test_zero_target_mass_and_zero_feed(self):
        self.x["specific_energy"]["purity"]["value"] = 0
        self.invalid("specific_energy")
        self.x["residue_leaching"]["feed_mass"]["value"] = 0
        self.invalid("residue_leaching")

    def test_missing_source_retained(self):
        self.x["residue_leaching"]["residue_grade"].pop("source")
        r = self.check("residue_leaching")
        self.assertIn("residue_grade", str(r["confidence.json"]))
        self.assertIn("residue_grade", r["extraction_log.md"])

    def test_auditable_and_never_training(self):
        for k in self.x:
            with self.subTest(k=k):
                r = self.check(k)
                self.assertFalse(r["training_allowed"])
                self.assertTrue(r["review_required"])
                for f in ("formula", "substitution", "result", "scope", "provenance.json",
                          "confidence.json", "extraction_log.md"):
                    self.assertTrue(r[f], f)
                json.dumps(r, allow_nan=False)

    def test_row_difference(self):
        r = self.check("check_oreread_row")["result"]
        self.assertAlmostEqual(r["difference_pp"], -0.1)
        self.assertAlmostEqual(r["calculated_pct"], 90)

    def test_unconfirmed_units_block_pass(self):
        self.x["check_oreread_row"].pop("same_grade_unit")
        r = self.check("check_oreread_row")
        self.assertEqual(r["status"], "conditional")
        self.assertIn("单位", str(r["warnings"]))

    def test_incomplete_and_wrong_metrics_abstain(self):
        x = self.x["check_oreread_row"]["row"]
        x["metrics"].pop("feed_grade")
        self.assertEqual(self.check("check_oreread_row")["status"], "insufficient")
        x["process"] = "电化学回收"
        self.assertEqual(self.check("check_oreread_row")["status"], "out_of_scope")

    def test_unsafe_or_unparseable_row(self):
        x = self.x["check_oreread_row"]["row"]
        for v in ["<0.01", "5±1.0", "NaN", "-5", ""]:
            with self.subTest(v=v):
                x["metrics"]["feed_grade"] = v
                self.assertEqual(self.check("check_oreread_row")["status"], "insufficient")

    def test_no_silent_basis_mix(self):
        self.x["check_oreread_row"]["row"]["basis"] = "总回收率"
        self.assertEqual(self.check("check_oreread_row")["status"], "out_of_scope")
