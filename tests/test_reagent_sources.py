"""Coded collectors need an explicit dosage context, not just a g/t suffix."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from oreread.documents import Library
from oreread.extraction import doses
from oreread.review import collect
from test_workbench import grouped


class ReagentEvidenceTests(unittest.TestCase):
    def test_confirmed_english_code(self):
        text = "A rougher TX-3 dosage of 35 g/t and an XY dosage at 10 g/t were tested."
        rows = doses(text)
        self.assertEqual([(r["reagent"],r["value"]) for r in rows],
                         [("TX-3","35"), ("XY","10")])
        for row in rows:
            a,b=row["span"]
            self.assertEqual(row["evidence"][a:b],row["value"]+" g/t")
        self.assertEqual(doses("The dosage of TX-3 was 7.5 g/t.")[0]["value"],"7.5")
        self.assertEqual(len(doses("PAX dosage was 5 g/t.")),1)

    def test_exclude_assays_ids_and_uncertain_intervals(self):
        for text in ("Ag grade of 19.32 g/t", "TX-3 35 g/t", "XY assay 48 g/t",
                     "The dosage of Cu was 6 g/t", "Sample TX-3 dosage at 12 g/t",
                     "TX-3 dosage at 40–60 g/t", "XY dosage was <10 g/t",
                     "TX-3 dosage at 10 g/t to 20 g/t"):
            self.assertEqual(doses(text),[],text)

    def read_table(self, label, title, mode):
        with TemporaryDirectory() as td:
            p=Path(td)/"trial.pdf"
            p.write_bytes(grouped(label=label,caption=title))
            if mode=="review":
                return collect(p)
            return Library(p.parent).read(p.name,1,1,mode)["pages"][0]

    def test_grouped_table_one_reagent_per_condition(self):
        title = "Effect of collector dosage on flotation."
        for mode in ("reagents","evidence","summary"):
            page=self.read_table("TX-3",title,mode)
            self.assertEqual(page["reagent_count"],2,mode)
            if mode!="summary":
                self.assertEqual([x["value"] for x in page["reagents"]],["15","25"])
                self.assertTrue(all(x["stage"] is None for x in page["reagents"]))
        out=self.read_table("TX-3",title,"review")
        rec=[r for r in out["records"] if r["kind"]=="reagent"]
        self.assertEqual(len(rec),2)
        loc=out["provenance"][rec[0]["id"]]
        self.assertEqual(loc["printed_table"],"3")
        self.assertEqual(loc["quote"],"TX-3 15 g/t")
        self.assertEqual(loc["fields"]["value"]["column"],1)
        self.assertEqual(len(loc["bbox"]),4)

    def test_non_dose_headers(self):
        for label,title in [("TX-3","Effects of sample grade."),
                            ("Au","Effect of collector dosage on flotation."),
                            ("Dose","Effect of collector dosage on flotation.")]:
            self.assertEqual(self.read_table(label,title,"reagents")["reagent_count"],0)
