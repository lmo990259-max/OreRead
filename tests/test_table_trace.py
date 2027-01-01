"""End-to-end tests use generated text PDFs only."""
import io
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook
from reportlab.pdfgen.canvas import Canvas

from oreread.documents import Library
from oreread.export import workbook
from oreread.review import collect
from oremind.data import paper_rows
from test_product_layouts import SPLIT
from oreread.extraction import analyze


def report(path,*,grade="Zn",closed=True):
    c=Canvas(str(path),pagesize=(600,450))
    c.setFont("Helvetica",8)
    c.drawString(40,410,"Table 3. Stage comparison")
    for y in (395,355,335,285,260):
        c.line(40,y,560,y)
    c.line(108,378,300,378)
    c.line(40,310,487,310)
    for x,y,text in [(70,370,"Name"),(203,382,"Yield, % of"),(140,364,"Process"),
                     (205,364,"Concentrate"),(270,364,"Ore"),(340,370,grade+" Grade, %"),
                     (430,380,"Zn Recovery, %"),(430,364,"per Process"),(522,370,"Current I, A"),
                     (280,341,"Trial mass = 4 kg"),(522,309,"0.70")]:
        c.drawCentredString(x,y,text)
    for y,labels in [(320,["Concentrate","30","15","5","21","89"]),
                     (295,["Tailings","70","35","12","0.7","11" if closed else "12"]),
                     (270,["Feed","100","50","17","7","100"])]:
        for x,text in zip((70,140,205,270,340,430),labels):
            c.drawCentredString(x,y,text)
    c.save()


class EvidenceTests(unittest.TestCase):
    def test_original_mass_columns_survive_preview_and_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"example.pdf"
            report(p)
            data=collect(p)
            items=[i for i in data["records"] if i["kind"]=="product"]
            self.assertEqual(len(items),2)
            req=dict(file=p.name,page=1,sha256=data["source"]["sha256"],record_ids=[items[0]["id"]])
            record=paper_rows(p.parent,req)[0]
            self.assertEqual(record["measurements"]["yield_pct"]["raw"],"30")
            self.assertEqual(record["condition_units"]["Current/A"],"A")
            self.assertEqual(record["locator"]["stage_source"]["source_row"][1:4],["30","15","5"])
            self.assertEqual(record["locator"]["basis"],"stage")
            output=io.BytesIO()
            workbook(data,output)
            raw=list(load_workbook(output)["原始分列"].values)
            self.assertTrue(any("30 | 15 | 5" in r[-1] for r in raw))

    def test_conflicting_element_or_nonclosing_pair_has_no_links(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"example.pdf"
            for case in [dict(grade="Cu"),dict(closed=False)]:
                report(p,**case)
                self.assertFalse([r for r in collect(p)["records"] if r["kind"]=="product"])

    def test_name_alone_does_not_establish_product(self):
        rows=[*SPLIT[:2],["Experiment A",*SPLIT[2][1:]]]
        self.assertFalse(analyze(rows)["experiments"])

    def test_observed_trials_keep_separate_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"design.pdf"
            c=Canvas(str(p),pagesize=(600,450))
            c.setFont("Helvetica",9)
            c.drawString(40,410,"Table 2. Design with observed values")
            for y in (390,370,340,280):
                c.line(40,y,560,y)
            for x,text in [(95,"Run"),(210,"Variables"),(385,"Responses")]:
                c.drawCentredString(x,377,text)
            for x,text in [(210,"A: Time (min)"),(345,"Cu Grade (%)"),(490,"Cu Recovery (%)")]:
                c.drawCentredString(x,350,text)
            for y,row in [(320,["1","10","18","80"]),(300,["2","15","19","83"])]:
                for x,text in zip((95,210,345,490),row):
                    c.drawCentredString(x,y,text)
            c.save()
            info=Library(p.parent).read(p.name,1,1,"evidence")["pages"][0]["tables"][0]
            self.assertEqual(info["candidate_count"],0)
            self.assertEqual([r["values"]["A: Time"] for r in info["process"]],["10","15"])
