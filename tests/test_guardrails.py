import unittest
from oreread.passages import passages
from oreread.extraction import doses,experiments
from oreread.process import process_table

class Limits(unittest.TestCase):
    def test_missing_basis(self):
        row=[["产品","产率/%","Au品位/(g/t)","Au回收率/%"],["精矿","5","31","78"]]
        self.assertEqual(experiments(row)[0]["basis"],"unspecified")

    def test_compact_stage_list(self):
        ds=doses("粗扫选丁黄药用量30+10 g/t")
        self.assertEqual([m['stage'] for m in ds],['粗选','扫选'])

    def test_dose_span(self):
        ds=doses("粗选丁黄药用量30+10 g/t，扫选丁黄药用量30+10 g/t")
        self.assertEqual([m['value'] for m in ds],["30","10","30","10"])
        self.assertTrue(all(d["stage"] is None for d in ds))

    def test_no_density_as_time(self):
        self.assertFalse(passages("surface 45 m and 50 mV/s"))
        self.assertFalse(passages("Control scan at 30 mV s−1."))

    def test_reference_conflict(self):
        row=[["Sample","pH","Reference","E (V vs. SCE)"],["Z","5","Ag/AgCl","0.305"]]
        a=process_table(row)["process"][0]
        self.assertIn("reference_conflict",a["flags"])
        self.assertIsNone(a["fields"]["potential"]["reference"])

    def test_no_reference_warning_for_cell(self):
        items=passages("槽电压为 2.4 V，时间 60 min。")[0]
        self.assertEqual(items['measurements'][0]['field'],'cell_voltage')
        self.assertNotIn('missing_reference',items['flags'])

    def test_no_unlabelled_numeric_pairs(self):
        self.assertFalse(experiments([["产品","产率/%","品位/%","回收率/%"],["铜精矿","12","20","76"]]))

    def test_keep_inequality(self):
        r=passages("样品 K1，金回收率≥85%。")[0]
        self.assertEqual(r["measurements"][0]["qualifier"],"≥")
        self.assertIn("qualified_value",r["flags"])

    def test_repeated_table_header(self):
        h=["Sample","pH","Time (min)","Cell voltage (V)"]
        row=[h,["Q","7","18","3.1"],h,["V","6","10","3"]]
        x=process_table(row)
        self.assertEqual(len(x["process"]),1)
        self.assertTrue(x["issues"])
