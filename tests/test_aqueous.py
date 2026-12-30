"""Small synthetic examples for aqueous circuits. No evaluation documents."""
from pathlib import Path
import tempfile
import unittest

from reportlab.pdfgen.canvas import Canvas

from oreread.process import process_table
from oreread.review import collect
from oreread.passages import measurements


def one(header, values):
    result = process_table([header, values])
    assert result and len(result["process"]) == 1, result
    return result["process"][0]


class Aqueous(unittest.TestCase):
    def test_leach_and_overall(self):
        x = one(["样品", "金作业浸出率/%", "金对原矿回收率/%", "金去除率/%"],
                ["T", "81.70", "40", "93"])
        self.assertEqual(x["values"], dict(sample="T", stage_leaching_pct="81.70",
                                             overall_recovery_pct="40", removal_pct="93"))
        self.assertEqual(x["fields"]["overall_recovery_pct"]["element"], "Au")

    def test_multiple_elements_and_missing_cell(self):
        x = one(["Run", "Li leaching %", "Co leaching %", "Cu stripping efficiency (%)"],
                ["R1", "28.40", "ND", "17"])
        self.assertEqual(x["values"]["leaching_pct.Li"], "28.40")
        self.assertIsNone(x["values"]["leaching_pct.Co"])
        self.assertEqual(x["fields"]["leaching_pct.Co"]["column"], 3)
        self.assertEqual(x["values"]["stripping_pct"], "17")
        self.assertEqual(x["fields"]["stripping_pct"]["element"], "Cu")

    def test_repeated_measurement_without_disambiguation(self):
        x = one(["Sample", "pH", "Time (h)", "Au recovery %", "Au recovery %"],
                ["S1", "3", "1", "22", "52"])
        self.assertFalse(any(k.startswith("recovery_pct") for k in x["values"]))
        self.assertIn("unknown_columns", x["flags"])

    def test_no_sample_electrowinning(self):
        x = one(["Potential (V vs Ag/AgCl)", "Time (h)", "Charge (C)", "CE (%)", "Au recovery (%)"],
                ["−0.24", "2", "72", "0.06", "94.20"])
        self.assertIn("missing_sample", x["flags"])
        self.assertEqual(x["fields"]["potential"]["reference"], "Ag/AgCl")
        self.assertEqual(x["values"]["current_efficiency"], "0.06")
        self.assertEqual(x["values"]["recovery_pct"], "94.20")
        self.assertEqual(x["values"]["charge"], "72")
        self.assertIn("abbreviated_efficiency", x["flags"])
        self.assertIn("current_efficiency", x["weak"])

    def test_no_electrical_context(self):
        x = one(["Sample","Time/h","pH","CE (%)"],["S1","2","4","70"])
        self.assertNotIn("current_efficiency", x["values"])
        self.assertFalse(process_table([["Time (h)", "pH"], ["2", "6"]]))
        self.assertFalse(process_table([["Product", "Time (h)", "Cu recovery %"], ["T", "2", "6"]]))

    def test_deposit_and_concentration(self):
        x = one(["样品","电流密度/mA·cm⁻²","金沉积层含量/%","沉积质量/g","电流效率/%","Au concentration (mg L⁻¹)"],
                ["1","−3","96.8","0.35","0.25","6.7"])
        self.assertEqual(x["values"]["density"], "-3")
        self.assertEqual(x["units"]["density"], "mA/cm2")
        self.assertEqual(x["units"]["concentration"], "mg/L")
        self.assertEqual(x["fields"]["concentration"]["element"], "Au")
        self.assertEqual(x["values"]["deposit_grade_pct"], "96.8")
        self.assertEqual(x["values"]["deposit_mass"], "0.35")
        self.assertNotIn("recovery_pct",x["values"])

    def test_cycle_header_electrode(self):
        x = one(["Cycles","Current density (mA cm−2)","Au recovery (%)","Current efficiency (%)","ECSA (cm²)"],
                ["50","-4","76","0.5","1.20"])
        self.assertEqual(x["values"]["pulse_cycles"],"50")
        self.assertNotIn("cycle_observation",x["flags"])
        self.assertEqual(x["values"]["electrode_area"],"1.20")

    def test_censored_and_non_physical(self):
        x = one(["编号","槽压/V","Au去除率/%","电量/C","电流效率/%","沉积质量/g"],
                ["B","1.2",">91","−2","101","-0.2"])
        self.assertIsNone(x["values"]["removal_pct"])
        self.assertEqual(x["fields"]["removal_pct"]["raw"],">91")
        self.assertIsNone(x["values"]["current_efficiency"])
        self.assertIsNone(x["values"]["deposit_mass"])
        self.assertEqual(x["values"]["charge"],"-2")
        self.assertNotIn("potential",x["values"])

    def test_bare_extraction_and_electroleaching(self):
        x = one(["编号","Ni extraction (%)","Cu电化学浸出率/%","Fe leaching recovery %"],
                ["A","78","31","54"])
        self.assertEqual(x["values"]["extraction_pct"],"78")
        self.assertEqual(x["values"]["electroleach_pct"],"31")
        self.assertEqual(x["values"]["leach_recovery_pct"],"54")
        self.assertNotIn("recovery_pct",x["values"])

    def test_voltage_conflict(self):
        x = one(["Sample","Potential (V vs. SCE)","Reference","Cell voltage (V)","Cu removal (%)"],
                ["A","−0.40","SHE","3.4","75"])
        self.assertIsNone(x["fields"]["potential"]["reference"])
        self.assertIn("reference_conflict",x["flags"])
        self.assertEqual(x["values"]["cell_voltage"],"3.4")
        self.assertNotIn("recovery_pct",x["values"])

    def test_prose_distinct_rates(self):
        items=measurements("金作业浸出率为81%，金对原矿回收率为43%，电流效率为0.41%，铜去除率为62%")
        self.assertEqual([(x["field"],x["value"]) for x in items],
            [("stage_leaching_pct","81"),("overall_recovery_pct","43"),
             ("current_efficiency","0.41"),("removal_pct","62")])
        self.assertEqual(items[1]["element"],"金")

    def test_initial_and_deposit(self):
        x = one(["Sample","[Au] at t = 0 (mg L⁻¹)","Deposit Au (wt.%)","E (V) vs. SCE"],
                ["A","4.0","98.0","0.13"])
        self.assertEqual(x["values"]["initial_concentration"], "4.0")
        self.assertEqual(x["fields"]["initial_concentration"]["element"], "Au")
        self.assertEqual(x["values"]["deposit_grade_pct"], "98.0")
        self.assertEqual(x["fields"]["potential"]["reference"], "SCE")

    def test_partial_measurements_are_not_mixed(self):
        result = process_table([["Time (h)", "Au recovery %"], ["4","—"], ["—","93"], ["6","66"]])
        self.assertEqual([r["row"] for r in result["process"]], [4])
        self.assertEqual(len(result["issues"]),4)

    def test_empty_reference_does_not_shift_other_columns(self):
        x = one(["Sample","Potential (V)","Charge (C)","Ni concentration (mg/L)"],
                ["A","0","4","-0.5"])
        self.assertIsNone(x["values"]["concentration"])
        self.assertEqual(x["values"]["potential"],"0")
        self.assertIn("missing_reference",x["flags"])

    def test_unresolved_recovery_basis_and_unit(self):
        x = one(["Sample", "pH", "Cu recovery %", "Au recovery %", "Ag recovery"],
                ["B", "2", "90", "10", "50"])
        self.assertIn("unknown_basis",x["flags"])
        self.assertIn("unknown_columns",x["flags"])
        self.assertEqual(x["values"]["recovery_pct.Au"],"10")
        self.assertNotIn("recovery_pct.Ag",x["values"])

    def test_pdf_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"ec.pdf"
            doc=Canvas(str(f),pagesize=(740,800))
            doc.drawString(40,735,"Table 2. Electrowinning")
            for i in range(6):
                doc.line(40+i*130,700,40+i*130,640)
            for i in range(3):
                doc.line(40,700-i*30,690,700-i*30)
            doc.setFont("Helvetica",9)
            for j,row in enumerate([["Potential (V vs SCE)","Time (h)","Charge (C)","CE (%)","Cu recovery (%)"],
                                    ["-0.15","2","780","91","64.8"]]):
                for i,value in enumerate(row):
                    doc.drawString(44+i*130,680-j*30,value)
            doc.save()
            out=collect(f)
            r=next(r for r in out["records"] if r["kind"]=="process")
            self.assertEqual(r["values"]["current_efficiency"],"91")
            self.assertEqual(r["values"]["recovery_pct"],"64.8")
            self.assertEqual(out["provenance"][r["id"]]["fields"]["recovery_pct"]["column"],5)
            self.assertFalse(r["training_allowed"])
