"""Explicit hydrometallurgical/electrochemical tables; no benchmark papers used."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from reportlab.pdfgen.canvas import Canvas

from oreread.process import process_table
from oreread.review import collect


class ProcessTests(unittest.TestCase):
    def test_chinese_chemistry(self):
        result=process_table([["编号","矿物","介质","pH","温度/℃","时间/min","金浸出率/%"],
                              ["A","黄铁矿","NaCl","3.5","40","30","72.0"],
                              ["B","黄铁矿","NaCl","2.0","25","30","—"]])
        a,b=result["process"]
        self.assertEqual(a["values"]["leaching_pct"],"72.0")
        self.assertEqual(a["fields"]["leaching_pct"]["element"],"Au")
        self.assertEqual(a["units"]["temperature"],"°C")
        self.assertIsNone(b["values"]["leaching_pct"])
        self.assertTrue(result["issues"])

    def test_reference_and_current(self):
        rows=[["Sample ID","Potential (mV vs. SCE)","Current density (mA/cm²)","Time (s)","Cu recovery %"],
              ["P1","−280","2.5","60","72.3"]]
        x=process_table(rows)["process"][0]
        self.assertEqual(x["fields"]["potential"]["reference"],"SCE")
        self.assertEqual(x["values"]["potential"],"-280")
        self.assertEqual(x["units"]["density"],"mA/cm2")
        self.assertNotIn("missing_reference",x["flags"])

    def test_missing_unit_and_reference(self):
        rows=[["Sample","pH","E/V","Time","Cell voltage (V)"],["P1","5","0.2","30","2.5"]]
        result=process_table(rows)
        x=result["process"][0]
        self.assertIn("missing_reference",x["flags"])
        self.assertNotIn("time",x["values"])
        self.assertEqual(x["values"]["cell_voltage"],"2.5")
        self.assertTrue(result["issues"])

    def test_no_guess(self):
        self.assertFalse(process_table([["A","B","C"],["1","2","3"]]))
        self.assertFalse(process_table([["产品","产率/%","铜品位/%","铜回收率/%"],["粗精矿","5","45","75"]]))
        t=process_table([["样品","pH","时间/min","Au浸出率/%"],["S1","4.2","30",">95"]])
        self.assertIsNone(t["process"][0]["values"]["leaching_pct"])
        self.assertEqual(t["process"][0]["fields"]["leaching_pct"]["raw"],">95")

    def test_pdf_to_record(self):
        with TemporaryDirectory() as d:
            f=Path(d)/"process.pdf"
            c=Canvas(str(f))
            c.drawString(40,720,"Table 5. Conditions")
            for i in range(5):
                c.line(40+130*i,700,40+130*i,640)
            for j in range(3):
                c.line(40,700-30*j,560,700-30*j)
            for j,row in enumerate([["Sample","pH","Time (min)","Au leaching %"],["B","2.5","60","68"]]):
                for i,v in enumerate(row):
                    c.drawString(44+130*i,680-30*j,v)
            c.save()
            data=collect(f)
            r=next(z for z in data["records"] if z["kind"]=="process")
            self.assertEqual(r['values']['leaching_pct'],"68")
            self.assertEqual(data['provenance'][r['id']]['fields']['leaching_pct']['column'],4)
            self.assertFalse(data['issues'])
