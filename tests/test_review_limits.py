"""Regression tests for unit spelling, range limits and per-run lab screening."""
import unittest

from oremind.knowledge import condition_match, Filters, lookup, scan, answer
from oreread.dose_columns import dose_column, dose_value
from test_dose_columns import grid_pdf
from test_lab import request, call, COMPARE


class QueryTests(unittest.TestCase):
    def test_staged_variants(self):
        col = "Rougher PAX dose (g/t)"
        for value, question in [(".50","粗选 PAX 0.5 g/t"),("20","粗选 PAX 20 g·t⁻¹"),
                                ("20","PAX 粗选 20 g/t"),("20","PAX rougher 20 g/t"),
                                ("20","粗选 PAX 20 g t−1")]:
            with self.subTest(question=question):
                self.assertTrue(condition_match(col,value,question))
        for wrong in ("PAX 扫选 20 g/t","PAX 粗选 20 kg/t","PAX 20 mg/L","Cu 粗选 20 g/t"):
            self.assertFalse(condition_match(col,"20",wrong))
        self.assertFalse(condition_match("Au grade (g/t)","20","20 g·t⁻¹"))
        self.assertFalse(condition_match("Test","01","1"))

    def test_zero_is_measured(self):
        self.assertEqual(dose_value(0,dose_column("PAX (g/t)")),"0")
        self.assertIsNone(dose_value(None,dose_column("PAX (g/t)")))

    def test_pdf_to_question(self):
        data = scan(grid_pdf())
        q = Filters(question="PAX 粗选 20 g·t⁻¹；PAX 扫选 5 g/t 锌精矿回收率")
        self.assertIn("72%",lookup([("s.pdf",data)],q)["answer"])
        self.assertEqual(lookup([("s.pdf",data)],Filters(
            question="PAX 粗选 5 g/t；PAX 扫选 20 g/t 锌精矿回收率"))["total"],0)

    def test_out_of_range_is_not_a_direct_answer(self):
        item = scan(grid_pdf())["rows"][0]
        for key,unit,value in [("grade","%","101"),("yield_pct","%","105"),
                               ("grade","g/t","1000001"),("recovery_pct","%","100.01"),
                               ("recovery_pct","g/t","55"),("grade","mL","23")]:
            item["values"][key] = value
            item["units"][key] = unit
            with self.subTest(key=key,unit=unit):
                self.assertIsNone(answer(item,key))


class RunBoundTests(unittest.TestCase):
    def test_mean_vs_each_run(self):
        d = request(COMPARE)
        d["criteria"][1]["minimum"] = 21
        r = call(COMPARE,d)["result"]
        self.assertEqual(r["pareto"],["T01","T02"])
        self.assertEqual(r["treatments"]["T02"]["outside_runs"],{"Cu grade":["T02-R03"]})
        d["criteria"][1]["scope"] = "each_run"
        r = call(COMPARE,d)["result"]
        self.assertEqual(r["pareto"],["T01"])
        self.assertEqual(r["treatments"]["T02"]["failed"],["Cu grade"])

    def test_bounds_on_unit_means(self):
        d = request(COMPARE)
        d["criteria"][1].update(scope="each_run",minimum=20)
        d["runs"][5]["metrics"]["Cu grade"]["readings"] = [18,22]
        self.assertIn("T02",call(COMPARE,d)["result"]["pareto"])

    def test_maximum_as_well_as_minimum(self):
        d = request(COMPARE)
        d["criteria"][0].update(scope="each_run",maximum=83)
        self.assertEqual(call(COMPARE,d)["result"]["pareto"],["T01"])
