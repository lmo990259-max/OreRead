"""Synthetic regressions written before the 0.2 parser changes."""
import unittest
from oreread.extraction import doses, experiments


class Relations(unittest.TestCase):
    def test_comma_chinese(self):
        items = doses("原矿金品位为3.2 g/t，粗选加入丁黄药30 g/t，扫选加入丁黄药10 g/t。")
        self.assertEqual([(x["stage"],x["value"]) for x in items],[("粗选","30"),("扫选","10")])

    def test_comma_english(self):
        rows = doses("Rougher PAX 30 g/t, scavenger PAX 10 g/t")
        self.assertEqual([x["stage"] for x in rows], ["Rougher", "scavenger"])

    def test_split_dose(self):
        rows = doses("粗选、扫选丁黄药用量为30+10 g/t。")
        self.assertEqual([(x["stage"],x["value"]) for x in rows],[("粗选","30"),("扫选","10")])
        self.assertTrue(all(x["stage"] is None for x in doses("粗选、扫选丁黄药用量为30+10+5 g/t。")))

    def test_no_stage_bleed(self):
        rows = doses("Rougher PAX 30 g/t, MIBC 10 g/t")
        self.assertIsNone(rows[1]["stage"])
        self.assertEqual(doses("Au grade 6 g/t, PAX 12 g/t")[0]["value"], "12")

    def test_upper_bound(self):
        self.assertEqual(doses("粗选丁黄药用量不低于15 g/t")[0]["qualifier"],"不低于")

    def test_greek_symbols(self):
        h=["产品","γ/%","ω(Au)/(g·t⁻¹)","ε(Au)/%"]
        got=experiments([h,["金精矿","4","60","80"]])
        self.assertEqual([(x["grade"], x["unit"]) for x in got],[("60","g/t")])

    def test_two_tier_component_first(self):
        rows=[["Product","Yield %","Au",None,"Cu",None],
              [None,None,"Grade (g/t)","Recovery %","Grade %","Recovery %"],
              ["Bulk","5","12","90","20","70"]]
        self.assertEqual([(x["element"],x["recovery_pct"]) for x in experiments(rows)],[("Au","90"),("Cu","70")])

    def test_two_tier_role_first_mixed(self):
        rows=[["产品","产率/%","品位",None,"回收率/%",None],
              [None,None,"Au/(g/t)","Cu/%","Cu","Au"],
              ["精矿","10","16","9","63","72"]]
        self.assertEqual([(x["element"],x["unit"],x["recovery_pct"]) for x in experiments(rows)],
                         [("Au","g/t","72"),("Cu","%","63")])

    def test_three_tier(self):
        h=[["产品","产率","品位",None,"回收率",None],
           [None,None,"Au","Cu","Cu","Au"],[None,"%","g/t","%","%","%"]]
        got=experiments(h+[["精矿","5","20","18","81","73"]])
        self.assertEqual([x["recovery_pct"] for x in got],["73","81"])

    def test_explicit_basis(self):
        rows=[["产品","产率/%","Cu品位/%","Cu作业回收率/%"],["精矿","3","24","89"]]
        self.assertEqual(experiments(rows)[0]["basis"],"stage")
        rows[0][-1]="Cu对原矿回收率/%"
        self.assertEqual(experiments(rows)[0]["basis"],"overall")

    def test_no_implicit_species_or_unit(self):
        for g,r in [("品位/%","回收率/%"),("Cu品位","Cu回收率/%"),("Cu品位/%","回收率/%"),
                    ("Cu品位/%","Zn回收率/%"),("Cu品位/%","Cu分布率/%")]:
            self.assertFalse(experiments([["产品","产率/%",g,r],["精矿","3","22","78"]]))

    def test_conditions(self):
        rows=[["Sample ID","pH","Product","Mass yield (%)","Cu grade %","Cu recovery %"],
              ["S1","8","Bulk","10","20","65"],["S1","9","Bulk","10","22","70"]]
        result=experiments(rows)
        self.assertEqual([x["sample"] for x in result],["S1","S1"])
        self.assertEqual([x["conditions"]["pH"] for x in result],["8","9"])

    def test_ambiguous_recovery(self):
        self.assertFalse(experiments([["产品","产率/%","金品位/(g/t)","金作业回收率/%","金对原矿回收率/%"],
                                      ["精矿","5","12","77","63"]]))

    def test_alternating_headers(self):
        rows=[["Product","Yield %","Cu grade %","Cu recovery %"],["C1","5","18","70"],
              ["Product","Yield %","Au grade g/t","Au recovery %"],["C2","4","54","73"]]
        self.assertEqual([(x["element"],x["grade"]) for x in experiments(rows)],[("Cu","18"),("Au","54")])
