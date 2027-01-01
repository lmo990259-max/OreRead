"""Generated grids cover explicit dosage columns. No paper excerpts or external fixtures."""
import io
import tempfile
import unittest
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from oremind.knowledge import Filters, lookup, scan
from oreread.documents import Library
from oreread.extraction import analyze
from oreread.review import collect

HEAD = ["Test", "pH", "Rougher PAX dose (g/t)", "Scavenger PAX dose (g/t)",
        "Product", "Yield %", "Zn grade %", "Zn recovery %", "Au grade g/t", "Au recovery %"]
BODY = [
    ["A", "9", "20", "5", "Concentrate", "12", "17", "72", "40", "61"],
    ["A", "9", "20", "5", "Tailings", "88", "0.9", "28", "0.3", "39"],
    ["B", "10", "20", "8", "Concentrate", "14", "15", "79", "28", "59"],
    ["B", "10", "20", "8", "Tailings", "86", "0.8", "21", "0.2", "41"],
]


def grid_pdf(header=HEAD, body=BODY, merged=True):
    stream = io.BytesIO()
    c = Canvas(stream, pagesize=(960, 490), invariant=1)
    c.setTitle("Synthetic staged collector trial")
    c.setFont("Helvetica", 9)
    c.drawString(22, 449, "Table 4. Two flotation stages")
    x = [22, 68, 103, 233, 379, 464, 530, 618, 728, 819, 930]
    rows = [header, *body]
    for x0 in x:
        c.line(x0, 432, x0, 432 - 26 * len(rows))
    for i in range(len(rows) + 1):
        y = 432 - 26 * i
        c.line(x[4] if merged and 0 < i < len(rows) and i % 2 == 0 else x[0], y, x[-1], y)
        if i == len(rows):
            continue
        for j, text in enumerate(rows[i]):
            if merged and i and j < 4 and i % 2 == 0:
                continue
            dy = 13 if merged and i and j < 4 else 0
            c.drawCentredString((x[j]+x[j+1])/2, y-16-dy, text)
    c.save()
    return stream.getvalue()


class DoseColumnTests(unittest.TestCase):
    def test_explicit_units_and_stages(self):
        data = analyze([HEAD, *BODY])
        self.assertEqual(len(data["experiments"]), 8)
        item = data["experiments"][1]
        self.assertEqual((item["element"],item["grade"],item["unit"]), ("Au","40","g/t"))
        self.assertEqual(len(item["conditions"]), 4)
        self.assertIn("5", item["conditions"].values())

    def test_supported_headers_without_guessing_other_columns(self):
        head = ["产品","产率/%","Au品位/(g/t)","Au作业回收率/%"]
        for label in ("粗选丁黄药用量/(g·t⁻¹)", "剂量 (kg/t)", "捕收剂用量/(g/t)",
                      "ML-8 dosage (g/t)", "MIBC (mg/L)", "Dosage of PAX, g/t"):
            rows = [[label,*head],["15","精矿","13","14","65"]]
            self.assertEqual(len(analyze(rows)["experiments"]),1,label)
        for label in ("Au (g/t)", "Ag dosage (g/t)","Cu dosage (g/t)", "As dose (mg/L)",
                      "样品/g/t", "PAX dose", "PAX grade (g/t)", "Dose (kg/t or g/t)",
                      "feed dosage (g/t)", "试样用量g/t","PAX dose (g/t)*"):
            rows = [[label,*head],["15","精矿","13","14","65"]]
            from oreread.dose_columns import dose_column
            self.assertIsNone(dose_column(label),label)
            result = analyze(rows)
            self.assertFalse(any(r["conditions"] for r in result["experiments"] + result["partial"]),label)
            if label == "PAX grade (g/t)":
                # A separate Au assay is still valid. A reagent is not a metal.
                self.assertEqual([r["element"] for r in result["experiments"]], ["Au"])
                self.assertFalse(any(r["element"] == "PAX" for r in result["partial"]))

    def test_reagent_acronym_cannot_supply_a_metal_assay(self):
        for name in ("PAX","MIBC","SIBX"):
            head = ["Product","Yield %",name+" grade %",name+" recovery %"]
            parsed = analyze([head,["Bulk","22","10","81"]])
            self.assertFalse(parsed["experiments"],name)
        for name in ("CaO","CuSO4","Zn","SiO2"):
            head = ["Product","Yield %",name+" grade %",name+" recovery %"]
            parsed = analyze([head,["Bulk","22","10","81"]])
            self.assertEqual(parsed["experiments"][0]["element"],name)

    def test_typed_filter_rejects_incomplete_constraints(self):
        from oremind.knowledge import interpret
        for text in ("=9", "pH=9; p H=10", "pH==10", "pH=9; "):
            with self.assertRaises(ValueError,msg=text):
                interpret(Filters(condition=text))


    def test_only_bounded_single_values(self):
        for text in ("15-20","10+5","<20","20 kg/t","15±1","", "trace", "–", "0.1 mg/L"):
            row = [*BODY[0]]
            row[2] = text
            parsed = analyze([HEAD,row])
            self.assertFalse(parsed["experiments"],text)
            self.assertEqual(len(parsed["partial"]),2,text)
        row[2] = "0"
        self.assertEqual(len(analyze([HEAD,row])["experiments"]),2)

    def test_merged_rows_link_to_their_own_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"stages.pdf"
            path.write_bytes(grid_pdf())
            data = collect(path)
            records = data["records"]
            doses = [r for r in records if r["kind"]=="reagent"]
            self.assertEqual([(x["values"]["stage"],x["values"]["value"]) for x in doses],
                             [("Rougher","20"),("Scavenger","5"),("Rougher","20"),("Scavenger","8")])
            for rec in doses:
                loc = data["provenance"][rec["id"]]
                self.assertEqual(loc["printed_table"],"4")
                self.assertEqual(loc["fields"]["value"]["row"],loc["row"])
                self.assertIn(loc["fields"]["value"]["column"],(3,4))
                self.assertEqual(loc["fields"]["reagent"]["row"],1)
                self.assertIn("PAX",loc["quote"])
            products = [r for r in records if r["kind"]=="product"]
            self.assertEqual(len(products),8)
            for r in products:
                loc = data["provenance"][r["id"]]
                dose = next(k for k in r["values"] if k.startswith("condition.Rougher"))
                self.assertEqual(loc["fields"][dose]["row"],2 if loc["row"] <= 3 else 4)
                self.assertEqual(r["units"][dose],"g/t")
            page=Library(path.parent).read(path.name,1,1,"reagents")["pages"][0]
            self.assertEqual(page["reagent_count"],4)


class CompoundFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = scan(grid_pdf())

    def ask(self, **kw):
        return lookup([("trial.pdf",self.index)], Filters(**kw))

    def test_all_constraints_must_hold_on_one_row(self):
        for q in ("pH=9; PAX 20 g/t 锌精矿回收率",
                  "粗选 PAX 20 g/t，扫选 PAX 5 g/t 锌精矿回收率",
                  "Zn concentrate recovery at pH=9; Rougher PAX 20 g/t"):
            result = self.ask(question=q)
            self.assertEqual(result["total"],1,q)
            self.assertIn("72%",result["answer"])
        for cond in ("pH=10; Scavenger PAX 5 g/t", "粗选 PAX 5 g/t", "PAX 40 g/t",
                     "PAX 20 kg/t", "40 g/t", "5 g/t; Test=B","PAX 8 g/t; pH=9"):
            self.assertEqual(self.ask(condition=cond)["total"],0,cond)

    def test_unknown_stage_and_multiple_hits_cannot_collapse(self):
        result = self.ask(question="PAX 20 g/t 锌精矿回收率")
        self.assertEqual(result["total"],2)
        self.assertIsNone(result["answer"])
        self.assertEqual(self.ask(question="pH=10; 8 g/t 锌尾矿品位")["total"],1)
        self.assertEqual(self.ask(question="9 g/t 锌精矿回收率")["total"],0)
        self.assertEqual(self.ask(question="PAX 5 g/t 金精矿品位")["hits"][0]["units"]["grade"],"g/t")

    def test_bad_constraint_never_silently_dropped(self):
        for condition in ("pH=; 20 g/t", "pH=9;;5 g/t", "PAX 20 g/t;", "pH=9;=5","pH=9; pH=10"):
            with self.assertRaises(ValueError, msg=condition):
                self.ask(condition=condition)

    def test_name_scope_applies_to_numeric_conditions(self):
        from oremind.knowledge import matches, interpret
        row=dict(values={}, conditions={"pH":"9","Test":"5"})
        for condition in ("pH=9","Test=5","pH=9; Test=5"):
            self.assertTrue(matches(row,interpret(Filters(condition=condition))))
        for condition in ("pH=5","Test=9","pH=9; Test=9"):
            self.assertFalse(matches(row,interpret(Filters(condition=condition))))
