"""Local review CLI and source-boundary regressions. All decisions use temporary synthetic data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_data import lab, paper, new_store, samples, ROOT


class ImportTests(unittest.TestCase):
    def test_same_study_cannot_silently_change_its_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            db = new_store(Path(temp))
            db.stage(lab())
            d = samples()["lab"]
            d["plan"]["controls"] = "A different grind size"
            changed = lab(d)
            with self.assertRaises(ValueError):
                db.stage(changed,{r["id"]:1 for r in changed})

    def test_store_rejects_supplied_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            db = new_store(Path(temp))
            row = lab()[0]
            with self.assertRaises(ValueError):
                db.stage([dict(row,state="approved")])
            self.assertEqual(db.find("lab")["total"],0)

    def test_lab_result_is_recomputed_from_inputs(self):
        from oremind.data.local import prepare
        from oremind.lab import calculate
        d = json.loads((ROOT/"lab.json").read_text("utf8"))["lab_compare"]["data"]
        bundle = calculate("lab_compare",d)
        bundle["result"] = {"bogus":"approved"}
        rows = prepare("lab",bundle)
        self.assertEqual(rows,lab())

    def test_bad_export_leaves_no_file(self):
        from oremind.data.local import save_export
        with tempfile.TemporaryDirectory() as temp:
            db = new_store(Path(temp))
            record = paper()[0]
            db.stage([record])
            dest = Path(temp)/"out.json"
            selection = {record["id"]:1}
            with self.assertRaises(ValueError):
                save_export(db,"paper",selection,dest)
            self.assertFalse(dest.exists())
            db.decide("paper",record["id"],1,"approve","test","synthetic test")
            save_export(db,"paper",selection,dest)
            self.assertFalse(json.loads(dest.read_text("utf8"))["training_allowed"])
            with self.assertRaises(FileExistsError):
                save_export(db,"paper",selection,dest)

    def test_noninteractive_approval_is_blocked(self):
        from oremind.data.local import review
        with tempfile.TemporaryDirectory() as temp:
            db = new_store(Path(temp))
            db.stage(lab())
            with patch("sys.stdin.isatty",return_value=False),self.assertRaises(ValueError):
                review(db,"lab",lab()[0]["id"],1)
            self.assertEqual(db.find("lab",state="approved")["total"],0)

    def test_preview_numbers_are_not_commands(self):
        from oremind.data.local import display
        self.assertNotIn(chr(27),display({"source":"bad"+chr(27)+"[2J"}))
        self.assertNotIn(chr(0x202e),display({"source":"abc"+chr(0x202e)+"bad"}))
