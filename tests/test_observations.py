"""Evidence-only trials, stage yield and spreadsheet compatibility."""
import unittest
import io
from openpyxl import load_workbook

from oreread.export import workbook
from test_product_layouts import page, DUAL, PREFIX


class ExportTests(unittest.TestCase):
    def lines(self,rows):
        d=page(rows)
        d.update(source=dict(file="synthetic.pdf",sha256="a"*64,pages=[1]),version="test",tables=[])
        stream=io.BytesIO()
        workbook(d,stream)
        return list(load_workbook(stream)["产品指标"].values)

    def test_dual_columns_keep_a_single_outlet(self):
        h,first,second=self.lines(DUAL)
        self.assertEqual(h[-2:],("核对提示","记录编号"))
        self.assertEqual((first[13],first[-3]),("90","72"))
        self.assertEqual((second[13],second[-3]),("10","8"))

    def test_no_extra_column_if_no_dual_records(self):
        self.assertEqual(len(self.lines(PREFIX)[0]),17)

    def test_concentration_with_moved_brackets(self):
        from oreread.column_products import label
        tokens=["矿浆浓度","质量分数","(",")","/","%"]
        self.assertEqual(label([dict(text=s,top=i,x0=i,x1=i+1) for i,s in enumerate(tokens)]),
                         "矿浆浓度(质量分数)/%")


class TrialTests(unittest.TestCase):
    def test_observations_never_fabricate_yields(self):
        from oreread.observations import measured
        data=measured([["Run","A: Time (min)","B: Field (T)","Zn Grade (%)","Zn Recovery (%)"],
                       ["1","40","0.2","32.6","81.4"]],"Table 2. Design with observed values")
        record=data["process"][0]
        self.assertEqual(record["fields"]["recovery_pct"]["element"],"Zn")
        self.assertEqual(record["values"]["A: Time"],"40")
        self.assertNotIn("yield_pct",record["values"])
        self.assertIn("missing_yield",record["flags"])

    def test_predicted_or_mismatched_columns_do_not_qualify(self):
        from oreread.observations import measured
        h=["Run","A: Time (min)","Zn Grade (%)","Zn Recovery (%)"]
        rows=[h,["1","10","32.6","81.4"]]
        self.assertIsNone(measured(rows,"Predicted and observed values"))
        h[-1]="Cu Recovery (%)"
        self.assertIsNone(measured(rows,"Observed values"))

    def test_ambiguous_design_rows_are_never_merged(self):
        from oreread.observations import measured
        rows=[["Run","A: Time (min)","Zn Grade (%)","Zn Recovery (%)"],
              ["1","10","32","81"],["1","12","30","85"]]
        self.assertIsNone(measured(rows,"Observed values"))

    def test_stage_only_and_closed_outlets(self):
        from oreread.stage_groups import outlets
        rows=[["Concentrate","20","4","1","21","70"],["Tailings","80","16","4","2","30"]]
        result=outlets(rows,"Group A","0.40")
        self.assertEqual(result[0][:4],["Group A","0.40","Concentrate","20"])
        rows[1][-1]="11"
        self.assertIsNone(outlets(rows,"Group A","0.40"))

    def test_proportions_not_counted_as_recovery(self):
        from oreread.observations import proportions
        self.assertTrue(proportions("Proportion/% Overflow Underflow Overflow Underflow"))
        self.assertFalse(proportions("An overflow proportion was measured."))
