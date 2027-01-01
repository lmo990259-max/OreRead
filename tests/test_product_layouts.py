"""Synthetic edge cases for product, condition and reporting boundaries."""
import unittest
from copy import deepcopy
from oreread.extraction import analyze
from oreread.review import page_records


SPLIT = [
    ["Name","Yield, %",None,"Grade, %",None,None,"Recovery, %",None],
    ["","","TiO 2","Al2O3","Fe","Fe","TiO 2","Al2O3"],
    ["Fine concentrate","15","31","14","9","20","80","40"],
    ["Coarse concentrate","5","11","3","4","10","5","5"],
    ["Concentrate total","20","26","11","7","30","85","45"],
    ["Tailings","80","2","3","2","70","15","55"],
    ["Ore","100","7","4","3","100","100","100"]]
DUAL = [
    ["产品名称","作业产率 / %","品位 Ta2O5 / %","Ta2O5 作业","回收率 / % 对原矿"],
    ["精矿","10","4.5","90","72"],["尾矿","90","0.05","10","8"],
    ["前段尾矿","100","0.5","100","80"]]
PREFIX = [["矿浆浓度(质量分数)/%","丁基黄药用量/(g·t-1)","精矿 产率 / %","精矿 品位 Cu / %","精矿 回收率 / %"],
          ["20","30","6","18","81"],["30","50","4","27","83"]]


def page(rows):
    data = analyze(rows)
    table = dict(index=1,rows=rows,method="alignment",bbox=[0,0,100,100],**data)
    return page_records(dict(page=1,tables=[table]),"a"*64)


class ColumnProducts(unittest.TestCase):
    def test_product_comes_from_header_with_evidence(self):
        p = page(PREFIX)
        r = p["records"][0]
        self.assertEqual(r["values"]["product"],"精矿")
        self.assertEqual(r["values"]["condition.丁基黄药用量/(g/t)"],"30")
        fields = p["provenance"][r["id"]]["fields"]
        self.assertEqual(fields["product"]["row"],1)
        self.assertEqual(fields["grade"]["column"],4)
        self.assertIn("精矿",fields["product"]["raw"])
        self.assertEqual(p["confidence"][r["id"]]["fields"]["product"],"context")

    def test_composite_reagent_is_one_condition(self):
        data = analyze([["药剂用量/(g·t-1)","尾矿产率/%","尾矿Cu品位/%","尾矿回收率/%"],
                        ["捕收剂 20+10","80","0.12","7"]])
        row = data["experiments"][0]
        self.assertEqual((row["element"],row["product"],row["condition"]),("Cu","尾矿","捕收剂 20+10"))

    def test_no_mixed_streams_or_unnamed_assay(self):
        for index,bad in [(2,"尾矿产率/%"),(3,"精矿品位/%"),(4,"精矿Zn回收率/%"),
                          (3,"精矿丁基黄药用量/g/t"),(4,"精矿回收率/g/t")]:
            rows=deepcopy(PREFIX)
            rows[0][index]=bad
            self.assertFalse(analyze(rows)["experiments"])

    def test_no_fill_on_blank_conditions(self):
        r = deepcopy(PREFIX)
        r[2][1]=""
        self.assertEqual(len(analyze(r)["experiments"]),1)
        self.assertEqual(len(analyze(r)["partial"]),1)


class DoubleRecovery(unittest.TestCase):
    def test_once_per_outlet_only(self):
        x=analyze(DUAL)["experiments"]
        self.assertEqual([(i["product"],i["basis"],i["recovery_pct"]) for i in x],
                         [("精矿","stage","90"),("尾矿","stage","10")])
        self.assertEqual(x[0]["recovery_column"],4)
        p=page(DUAL)
        rec=p["records"][0]
        self.assertEqual(rec["values"]["overall_recovery_pct"],"72")
        self.assertEqual(p["provenance"][rec["id"]]["fields"]["overall_recovery_pct"]["column"],5)

    def test_swapped_recovery_headings(self):
        rows=deepcopy(DUAL)
        for row in rows:
            row[3],row[4]=row[4],row[3]
        self.assertEqual(analyze(rows)["experiments"][0]["recovery_column"],5)

    def test_no_conflation(self):
        for i,bad in [(1,"产率/%"),(2,"Fe品位/%"),(3,"Ta2O5对原矿"),(4,"回收率/%")]:
            rows=deepcopy(DUAL)
            rows[0][i]=bad
            self.assertFalse(analyze(rows)["experiments"])


class CenteredHeaders(unittest.TestCase):
    def test_grade_groups_follow_component_not_position(self):
        data=analyze(SPLIT)["experiments"]
        self.assertEqual(len(data),9)
        row=next(x for x in data if x["element"]=="TiO2")
        self.assertEqual((row["grade"],row["recovery_pct"],row["recovery_column"]),("31","80",7))

    def test_transposed_letters_flagged_with_strict_pairing(self):
        rows=deepcopy(SPLIT)
        rows[0][3]="Garde, %"
        p=page(rows)
        self.assertIn("header_typo",p["confidence"][p["records"][0]["id"]]["flags"])
        rows[1][-1]="Zn"
        self.assertFalse(analyze(rows)["experiments"])

    def test_disallow_duplicate_assay_and_ambiguous_units(self):
        for i,j,bad in [(1,2,"Fe"),(0,3,"Grade"),(1,2,"TiO2*"),(1,3,"Au g/t"),(0,6,"Grade %")]:
            rows=deepcopy(SPLIT)
            rows[i][j]=bad
            self.assertFalse(analyze(rows)["experiments"])

    def test_missing_yield_is_explained(self):
        rows=[["Run","Temperature","Fe grade (%)","Fe recovery (%)"],["1","650","65","80"]]
        data=analyze(rows)
        self.assertFalse(data["experiments"])
        self.assertIn("产率",str(data["issues"]))
