"""Synthetic regression cases. No external papers or network."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from oreread.documents import Library
from oreread.extraction import doses, experiments
from oreread.checks import mass, metal, Mass, Assay


class TestEvidence(unittest.TestCase):
    def test_grade_and_stage(self):
        text = "金品位 6 g/t；粗选丁基黄药用量30 g/t；扫选丁基黄药用量10 g/t。"
        got = doses(text)
        self.assertEqual([(x["stage"], x["value"]) for x in got], [("粗选","30"), ("扫选","10")])
        self.assertEqual(doses("Au grade 22 g/t. Ag 53 g/t. Sample A 11 g/t."), [])

    def test_english_doses(self):
        result = doses("Rougher PAX 15 g/t; Scavenger MIBC 6 g/t")
        self.assertEqual([x["reagent"] for x in result], ["PAX", "MIBC"])
        self.assertEqual([x["stage"].lower() for x in result], ["rougher", "scavenger"])

    def test_multimetal_order(self):
        rows = [["Test","Product","Yield %","Cu grade %","Au grade g/t","Au recovery %","Cu recovery %"],
                ["A","Concentrate","4","24","7.2","70","80"],
                ["B","Concentrate","2","20","8.2","67","81"]]
        pairs = experiments(rows)
        result = {(x["condition"],x["element"]):(x["grade"],x["unit"],x["recovery_pct"]) for x in pairs}
        self.assertEqual(len(pairs),4)
        self.assertEqual(result["A","Au"],("7.2","g/t","70"))
        self.assertEqual(result["B","Cu"],("20","%","81"))

    def test_compound_headers(self):
        rows = [["产品名称","产率/%","品位/%",None,"回收率/%",None],
                [None,None,"Pb","Zn","Zn","Pb"],
                ["铅精矿","10","51","2","6","82"],
                ["合计","100","7","6","100","100"]]
        self.assertEqual([(x["element"],x["recovery_pct"]) for x in experiments(rows)],
                         [("Pb","82"),("Zn","6")])

    def test_incomplete_or_ambiguous(self):
        titles=["Product","Yield %","Cu grade %","Cu recovery %"]
        self.assertFalse(experiments([titles,["Tailings","90","","27"]]))
        self.assertFalse(experiments([titles,["Feed","100","5","100"]]))
        self.assertFalse(experiments([titles,["Tails","90","2","127"]]))
        self.assertFalse(experiments([titles+["Cu grade %"],["Tails","90","2","27","3"]]))
        self.assertFalse(experiments([titles[:3]+["Zn recovery %"],["Tails","90","2","27"]]))
        self.assertFalse(experiments([["试验条件"]+titles,["","Tails","90","2","27"]]))
        self.assertFalse(experiments([titles[:2]+["Au dosage g/t","Au recovery %"],["Tails","90","2","27"]]))

    def test_files(self):
        with TemporaryDirectory() as d:
            lib=Library(Path(d))
            (Path(d)/"bad.pdf").write_bytes(b"this is not a PDF")
            for path in ["bad.pdf","../bad.pdf","/etc/passwd","dir/x.pdf","z:h.pdf",r"..\f.pdf","https://x/x.pdf","NUL.pdf"]:
                with self.subTest(path=path), self.assertRaises(ValueError):
                    lib.snapshot(path)

    def test_mass(self):
        rows=[Mass(product="铜精矿",yield_pct=4),Mass(product="尾矿",yield_pct=96)]
        self.assertTrue(mass(rows)["within_tolerance"])
        self.assertFalse(mass([rows[0],Mass(product="尾矿",yield_pct=92)])["within_tolerance"])
        with self.assertRaises(ValueError):
            mass([rows[0],rows[0]])

    def test_metal_check(self):
        rows=[Assay(product="铜精矿",yield_pct=4,grade=24,recovery_pct=80),
              Assay(product="尾矿",yield_pct=96,grade=0.25)]
        x=metal("A","闭路","Cu","%",1.2,rows)
        self.assertIsNone(x["reported_sum_pct"])
        self.assertTrue(x["warnings"])
        self.assertEqual(x["products"][1]["calculated_pct"],"20.0000")
