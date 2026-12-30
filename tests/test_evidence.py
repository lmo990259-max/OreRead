import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from reportlab.pdfgen.canvas import Canvas

from oreread.documents import Library
from oreread.passages import passages


class Passages(unittest.TestCase):
    def test_caption_and_prose(self):
        text = ("图 3 黄铁矿的阻抗谱，样品 A1，pH 3.5，温度为 25 ℃，电位为 -250 mV vs. SCE，反应时间 30 min。\n"
                "Sample B: pH 6.0, 40 °C, leaching efficiency 82.1%.\n"
                "As shown in Fig. 5, further tests are needed.")
        result=passages(text)
        self.assertEqual([x['kind'] for x in result],["figure","text"])
        f,b=result
        self.assertEqual(f['number'],"3")
        self.assertEqual(f['sample'],"A1")
        self.assertEqual(b['sample'],"B")
        self.assertEqual([(m['field'],m['value']) for m in f['measurements']],
                         [('ph','3.5'),('temperature','25'),('potential','-250'),('time','30')])
        self.assertEqual(f['measurements'][2]["reference"],"SCE")
        self.assertEqual(b['measurements'][-1]['field'],'leaching_pct')
        for item in result:
            for m in item["measurements"]:
                a,z=m["span"]
                self.assertEqual(item["quote"][a:z],m["raw"])

    def test_no_implicit_cross_sample(self):
        r=passages("Sample A and Sample B: pH 3 and pH 6.\nFig. 2. EIS spectra\nTable 4 Test conditions")
        self.assertIsNone(r[0]["sample"])
        self.assertIn("ambiguous_sample",r[0]["flags"])
        self.assertEqual([(x["kind"],x["number"]) for x in r[1:]],[("figure","2"),("table","4")])

    def test_ranges_and_reference(self):
        r=passages("样品 S3，pH 2–4，电流密度 10 mA/cm²，电位 250 mV，金回收率 80%。")[0]
        self.assertEqual(r["measurements"][0]["value"],"2~4")
        self.assertIn("missing_reference",r["flags"])
        self.assertEqual(r["measurements"][1]["unit"],"mA/cm2")
        self.assertEqual(r["measurements"][-1]["field"],"recovery_pct")

    def test_no_guessing(self):
        r=passages("Fig. 4. Model fits.\nThe curve increases with time.\npH was adjusted.\nSee Table 2.")
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["measurements"],[])

    def test_time_and_grade(self):
        r=passages("Sample Z: Au grade 4.3 g/t, recovery 82% after 2 h. Sample Q: pH 5.")
        self.assertEqual([x["sample"] for x in r],["Z","Q"])
        self.assertEqual([m["field"] for m in r[0]["measurements"]],["grade","recovery_pct","time"])


def make_pdf(path, merge=True):
    c=Canvas(str(path),pagesize=(610,790),invariant=1)
    c.drawString(40,752,"Sample R1: pH 6.0, 25 C, 20 min. Rougher PAX 30 g/t, scavenger PAX 10 g/t.")
    c.drawString(40,710,"Table 12. Product assays")
    rows=[["Test","Product","Yield %","Au grade g/t","Au recovery %"],
          ["A","Concentrate","5","48","80"],["","Tails","95","0.63","20"],
          ["B","Tails","91","0.75","ND"]]
    for i in range(6):
        c.line(40+106*i,690,40+106*i,570)
    for j in range(5):
        c.line(146 if j==2 and merge else 40,690-j*30,570,690-j*30)
    for j,row in enumerate(rows):
        for i,v in enumerate(row):
            c.drawString(44+i*106,670-j*30,v)
    c.drawString(40,530,"Fig. 4. Sample R1: leaching rate 77%, 30 min.")
    c.showPage()
    c.rect(20,300,160,60)
    c.save()


class Paper(unittest.TestCase):
    def test_evidence(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"a.pdf"
            make_pdf(f)
            lib=Library(f.parent)
            a=lib.read(f.name,1,2,"evidence")
            p=a['pages'][0]
            self.assertTrue(a['pages'][1]['warnings'])
            t=p['tables'][0]
            self.assertEqual(t['printed_table'],"12")
            self.assertEqual(t['candidate_count'],2)
            self.assertEqual(t['experiments'][1]["condition_sources"]['Test'],dict(row=2,column=1))
            self.assertEqual(t['partial'][0]['grade'],"0.75")
            self.assertEqual([x["stage"] for x in p["reagents"]],["Rougher","scavenger"])
            self.assertEqual(p["passages"][-1]["number"],"4")
            self.assertEqual(t['experiments'][1]['condition'],"A")
            self.assertEqual(len(t["bbox"]),4)
            self.assertTrue(t['issues'])

    def test_no_false_merge(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"a.pdf"
            make_pdf(f,False)
            t=Library(f.parent).read(f.name,1,1,"experiments")["pages"][0]["tables"][0]
            self.assertEqual(len(t["experiments"]),1)
            self.assertEqual(len(t["partial"]),2)

    def test_borderless(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"a.pdf"
            c=Canvas(str(f))
            c.drawString(50,760,"Table 2. Gold assay")
            for j,row in enumerate([["Product","Yield %","Au grade g/t","Au recovery %"],
                                    ["Concentrate","5","48","80"],["Tails","95","0.63","20"]]):
                for i,s in enumerate(row):
                    c.drawString(50+125*i,730-j*20,s)
            c.save()
            t=Library(f.parent).read(f.name,1,1,"experiments")["pages"][0]["tables"][0]
            self.assertEqual(t["candidate_count"],2)
            self.assertEqual(t["printed_table"],"2")

class MoreConditions(unittest.TestCase):
    def test_short_reference(self):
        r=passages("样品 P1，电位为 -250 mV vs. SCE，电流密度 10 mA/cm2。")[0]
        self.assertEqual(r["measurements"][0]["reference"],"SCE")
        self.assertEqual(r["measurements"][1]["field"],"density")

    def test_separate_test(self):
        r=passages("Test A: Au grade 3.00 g/t in the feed.")[0]
        self.assertIsNone(r["sample"])
        self.assertEqual(r["test"],"A")

    def test_qualifier_and_concentration(self):
        r=passages("Sample S4: 0.5 mol/L NaCl, 150 mV vs. Ag/AgCl.")[0]
        self.assertEqual(r["measurements"][0]["solute"],"NaCl")
        self.assertNotIn("missing_reference",r["flags"])
        r=passages("样品 P1，NaCl 浓度为 0.3 mol/L，pH 3。")[0]
        self.assertEqual(r["measurements"][0]["solute"],"NaCl")
