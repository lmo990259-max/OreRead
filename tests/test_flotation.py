"""Synthetic regression tests for mixed units and locked cycle results."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from reportlab.pdfgen.canvas import Canvas

from oreread.extraction import analyze
from oreread.process import process_table
from oreread.review import collect

HEAD = ["Product", "Yield/%", "Grade/%", "", "Recovery/%", ""]
ROW = ["Concentrate", "10", "11.7", "215", "74", "32"]
CYCLE = ["Cycle", "Grade (WO₃%)", "ER", "Recovery (%)", "Yield (%)"]


class Flotation(unittest.TestCase):
    def test_star_does_not_poison_other_components(self):
        t = analyze([HEAD, ["", "", "Cu", "Ag *", "Cu", "Ag *"], ROW])
        self.assertEqual([(v["element"], v["recovery_pct"]) for v in t["experiments"]], [("Cu", "74")])
        self.assertFalse(t["partial"])
        self.assertTrue(any("Ag" in v["reason"] for v in t["issues"]))

    def test_contradictory_recovery_unit(self):
        t = analyze([HEAD, ["", "", "Cu", "Ag (g/t)", "Cu", "Ag (g/t)"], ROW])
        self.assertEqual(len(t["experiments"]), 1)
        ag, = t["partial"]
        self.assertEqual((ag["grade"], ag["unit"], ag["recovery_pct"]), ("215", "g/t", None))
        self.assertEqual(ag["grade_column"], 4)
        self.assertEqual(ag["recovery_column"], 6)
        self.assertTrue(any("冲突" in x for x in ag["reasons"]))
        self.assertTrue(any("g/t" in v["reason"] for v in t["issues"]))

    def test_explicit_grade_only_override_reordered(self):
        t = analyze([HEAD, ["", "", "Cu", "Ag(g/t)", "Ag", "Cu"], ROW])
        pairs = {v["element"]: v for v in t["experiments"]}
        self.assertEqual(pairs["Ag"]["recovery_pct"], "74")
        self.assertEqual(pairs["Ag"]["unit"], "g/t")
        self.assertEqual(pairs["Cu"]["recovery_pct"], "32")

    def test_mismatched_or_duplicate_subheaders_rejected(self):
        for sub in (["Cu", "Ag*", "Cu", "Zn*"], ["Cu","Cu*","Cu","Cu*"], ["Cu","Ag*", "Cu","?"]):
            self.assertFalse(analyze([HEAD, ["", ""] + sub, ROW])["headers"])

    def test_transposed_uncertainties_are_not_point_values(self):
        rows = [["", "A", "B", "Feed"],
                ["Mass", "62 ± 1.1", "38 ± 1.1", "–"],
                ["Recovery", "103.3 ± 5", "0.3 ± 0.1", "–"]]
        result = analyze(rows)
        self.assertFalse(result["experiments"] or result["partial"])
        self.assertEqual([x["row"] for x in result["issues"]], [2,3])
        self.assertIn("±",result["issues"][-1]["reason"])

    def test_cycle_is_not_a_product(self):
        rows = [CYCLE, ["1", "61.32", "115", "82.5", "0.48"],
                ["Average (3–5)", "63.42", "120", "85", "0.51"]]
        self.assertFalse(analyze(rows)["experiments"])
        a,b = process_table(rows)["process"]
        self.assertEqual(a["fields"]["grade"]["element"], "WO3")
        self.assertEqual(a["values"]["yield_pct"], "0.48")
        self.assertEqual(a["values"]["er"], "115")
        self.assertIn("missing_analyte", a["flags"])
        self.assertIsNone(a["fields"]["recovery_pct"]["element"])
        self.assertIn("cycle_summary", b["flags"])
        self.assertNotIn("cycle_summary", a["flags"])

    def test_cycle_rejects_bad_measurements_and_duplicate_identifiers(self):
        rows = [["循环", "铜品位/%", "铜回收率/%", "产率/%"], ["3", "101", "91", "<1"]]
        a, = process_table(rows)["process"]
        self.assertIsNone(a["values"]["grade"])
        self.assertIsNone(a["values"]["yield_pct"])
        self.assertEqual(a["fields"]["recovery_pct"]["element"], "Cu")
        self.assertFalse(process_table([["Cycle", *CYCLE], ["1", "2", "4", "3", "40", "7"]]))

    def test_grid_to_process(self):
        with TemporaryDirectory() as d:
            f = Path(d) / "example.pdf"
            doc = Canvas(str(f))
            doc.drawString(40, 720, "Table 3. Concentrate per cycle")
            for i in range(6):
                doc.line(40+i*104,700,40+i*104,640)
            for i in range(3):
                doc.line(40,700-i*30,560,700-i*30)
            for j,row in enumerate([[s.replace("₃", "3") for s in CYCLE], ["1","66","124","85","0.3"]]):
                for i,s in enumerate(row):
                    doc.drawString(43+i*104,680-j*30,s)
            doc.save()
            data = collect(f)
            r, = [x for x in data["records"] if x["kind"]=="process"]
            self.assertEqual(r["values"]["grade"], "66")
            self.assertEqual(data["provenance"][r["id"]]["fields"]["grade"]["column"], 2)
            self.assertEqual(data["confidence"][r["id"]]["fields"]["recovery_pct"], "low")
            self.assertFalse([x for x in data["records"] if x["kind"]=="product"])
