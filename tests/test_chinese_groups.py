"""Independent, generated layouts with two Chinese three-line tables on one page."""
import io
import unittest

import pdfplumber
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

from oremind.knowledge import scan, Filters, lookup
from oreread.extraction import analyze
from oreread.documents import Library


def make_page(*, twice=False, omit=False, mismatched=False, titles=("捕收剂种类","抑制剂种类"),
              extra=False, shift=3, missing_line=False, wrong_sum=False, unmarked=False,
              feed_name="给矿", bad_last=False, settings=("RX-3","RX-9")):
    out=io.BytesIO()
    c=canvas.Canvas(out,pagesize=(480,630),invariant=1)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))

    def put(x,y,s):
        c.setFont("STSong-Light" if any(ord(t)>255 for t in s) else "Helvetica",9)
        c.drawCentredString(x,y,s)

    def table(y,title,index):
        # Two superheaders, reversed recovery order, labels and digits on different baselines.
        put(110,y+10,"Table")
        put(135,y+10,str(index)+".")
        put(210,y+10,"Flotation trials")
        def line(a,b,d):
            c.line(a,y-d,b,y-d)
        line(25,454,0)
        line(201,324,16)
        line(326,454,16)
        line(25,454,31)
        put(66,y-11,title[:3])
        put(66,y-25,title[3:])
        put(129,y-11,"产品")
        put(129,y-25,"名称")
        put(177,y-17,"作业产率/%")
        put(262,y-11,"品位/%")
        put(389,y-11,"作业回收率/%" if not unmarked else "回收率/%")
        for x,element in zip([230,292,357,421],["Fe","Zn","Zn","Cu" if mismatched else "Fe"]):
            put(x,y-27,element)
        for batch in range(2):
            y0=y-31-54*batch
            if not (missing_line and batch==0):
                line(25,454,31+54*(batch+1))
            if not (omit and batch):
                put(66,y0-30,settings[batch])
            if extra:
                put(66,y0-12,"RX-0")
            for i, (product, m, g, z, rz, r) in enumerate([
                ("精矿","10","13","24","74","81"),
                ("尾矿","83" if wrong_sum or (bad_last and batch) else "90","0.2","0.3","26","19"),
                (feed_name,"100","1.5","2.6","100","100")]):
                y1=y0-13-18*i
                put(129,y1+shift,product)
                for x,value in zip([177,230,292,357,421],[m,g,z,rz,r]):
                    put(x,y1,value)
    table(578,titles[0],3)
    if twice:
        table(359,titles[1],4)
    c.save()
    return out.getvalue()


class StackedTests(unittest.TestCase):
    def test_two_aligned_groups(self):
        for shift in (0,3,6):
            index = scan(make_page(shift=shift))
            self.assertEqual(len(index["rows"]),8)
            result = lookup([("dual.pdf",index)], Filters(question="RX-9 锌精矿作业回收率"))
            self.assertEqual(result["total"],1)
            hit = result["hits"][0]
            self.assertEqual(hit["conditions"],{"捕收剂种类":"RX-9"})
            self.assertEqual(hit["values"]["grade"],"24")
            self.assertEqual(hit["values"]["recovery_pct"],"74")
            self.assertEqual(hit["values"]["basis"],"stage")
            self.assertIn("74%",result["answer"])
            self.assertEqual(hit["locator"]["printed_table"],"3")
            self.assertIn("grouped_condition",hit["confidence"]["flags"])

    def test_separate_tables_with_identical_x_extents(self):
        with pdfplumber.open(io.BytesIO(make_page(twice=True))) as pdf:
            page = dict(page=1,warnings=[])
            Library.process(pdf.pages[0],page,"evidence")
        self.assertEqual(len(page["tables"]),2)
        self.assertEqual([t["printed_table"] for t in page["tables"]],["3","4"])
        self.assertEqual([len(t["experiments"]) for t in page["tables"]],[8,8])
        for i,t in enumerate(page["tables"]):
            key=("捕收剂种类","抑制剂种类")[i]
            self.assertEqual(t["experiments"][0]["conditions"],{key:"RX-3"})
            self.assertEqual(t["experiments"][4]["conditions"],{key:"RX-9"})

    def test_incompatible_blocks_never_become_product_groups(self):
        for kw in (dict(omit=True),dict(extra=True),dict(mismatched=True),
                   dict(missing_line=True),dict(wrong_sum=True),dict(titles=("编号样品","产品名称"))):
            data = scan(make_page(**kw))
            self.assertEqual(data["rows"],[],kw)

    def test_a_stage_yield_does_not_prove_stage_recovery(self):
        rows = scan(make_page(unmarked=True))["rows"]
        self.assertEqual(len(rows),8)
        self.assertTrue(all(v["values"]["basis"]=="unspecified" for v in rows))

    def test_unbalanced_sibling_is_flagged_and_separate(self):
        data = scan(make_page(bad_last=True))
        self.assertEqual(len(data["rows"]),4)
        self.assertEqual(data["incomplete"],4)
        self.assertTrue(all(v["conditions"]=={"捕收剂种类":"RX-3"} for v in data["rows"]))
        self.assertTrue(any("合计" in r["note"] for r in data["warnings"]))

    def test_stage_feed_and_quantitative_headers(self):
        for feed in ("粗选给矿","精选给矿","扫选给矿"):
            data=scan(make_page(feed_name=feed))
            self.assertEqual(len(data["rows"]),8,feed)
            self.assertFalse(any(feed in x["values"]["product"] for x in data["rows"]))
        from oreread.stacked import condition_title
        self.assertEqual(condition_title("粒级 产品 -38 μm 占比 名称 / %"),"粒级-38μm占比/%")
        self.assertIsNone(condition_title("粒级 产品 -38 μm 占比 名称"))

    def test_distinct_stage_and_feed_explanation(self):
        cols = ["产品 名称","作业 产率 / %","品位 Nb2O5","/ % S","作业回收率 S","/ % Nb2O5"]
        a = analyze([cols,["硫精矿","21","1.2","46","86","9"],
                           ["浮硫尾矿","79","2","0.2","14","91"],
                           ["给矿 入选重产品 ( )","100","1.9","10","100","100"]])
        self.assertEqual(len(a["experiments"]),4)
        self.assertEqual(a["experiments"][0]["element"],"Nb2O5")
        self.assertEqual(a["experiments"][0]["basis"],"stage")
        self.assertEqual(a["experiments"][0]["recovery_pct"],"9")
        self.assertFalse(any(r["product"].startswith("给矿") for r in a["experiments"]))
