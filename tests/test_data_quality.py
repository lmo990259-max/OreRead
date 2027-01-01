"""Quality checks are independent of human approval and pagination."""
import tempfile
import unittest
from pathlib import Path

from test_data import new_store, paper, lab, samples


class QualityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = new_store(Path(tmp.name))

    def test_overlapping_gaps_counted_once(self):
        from oremind.data.sources import quality
        a,b = paper()
        a["conditions"] = {}
        a["flags"] += ["no_conditions","missing_condition"]
        summary = quality([a,b])
        self.assertEqual(summary["missing_condition"],1)
        self.assertEqual(summary["unknown_basis"],2)
        self.assertEqual(summary["both"],1)
        self.assertEqual(summary["with_gap"],2)

    def test_summary_covers_all_matching_records_not_just_first_page(self):
        self.db.stage(paper())
        r = self.db.find("paper",limit=1,issue="unknown_basis")
        self.assertEqual(len(r["items"]),1)
        self.assertEqual(r["quality"]["unknown_basis"],2)
        self.assertEqual(r["quality"]["with_gap"],2)
        self.assertEqual(self.db.find("paper",issue="missing_condition")["total"],0)

    def test_approval_keeps_context_gap(self):
        first = paper()[0]
        self.db.stage([first])
        self.db.decide("paper",first["id"],1,"approve","test","simulated")
        d = self.db.export("paper",{first["id"]:1})
        self.assertEqual(d["quality"]["with_gap"],1)
        self.assertEqual(self.db.find("paper",state="pending")["quality"]["with_gap"],0)

    def test_lab_has_no_paper_gap(self):
        raw = samples()["lab"]
        raw["runs"][0]["metrics"]["Cu recovery"]["readings"]=[70,74]
        self.db.stage(lab(raw))
        q = self.db.find("lab")["quality"]
        self.assertEqual(q["with_gap"],0)
        self.assertEqual(q["technical_mean"],1)
        self.assertEqual(self.db.find("lab",issue="technical_mean")["total"],1)
        with self.assertRaises(ValueError):
            self.db.find("lab",issue="unknown_basis")

    def test_current_version_only(self):
        raw = samples()["lab"]
        first = lab(raw)[0]
        self.db.stage([first])
        raw["runs"][0]["metrics"]["Cu recovery"]["readings"]=[70,74]
        self.db.stage([lab(raw)[0]],{first["id"]:1})
        self.assertEqual(self.db.find("lab")["quality"]["technical_mean"],1)
        self.assertEqual(self.db.find("lab")["total"],1)
