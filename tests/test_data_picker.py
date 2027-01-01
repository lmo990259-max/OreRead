"""Select visible product rows by page without preparing a JSON document."""
import contextlib
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from test_data import ROOT, new_store, paper


class PickerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.db = new_store(base / "review")
        self.root = base / "papers"
        self.root.mkdir()
        self.pdf = self.root / "合成论文.PDF"
        shutil.copyfile(ROOT / "OreRead-demo.pdf", self.pdf)

    def pick(self, *values):
        from oremind.data.local import pick_pdf
        with patch("builtins.input", side_effect=values), contextlib.redirect_stdout(io.StringIO()):
            return pick_pdf(self.root)

    def test_file_and_row_choice(self):
        from oremind.data import paper_rows
        req = self.pick("1","1","2")
        self.assertEqual(req["file"], self.pdf.name)
        self.assertFalse(req["include_previous_header"])
        self.assertEqual(paper_rows(self.root,req),paper()[1:])

    def test_cancel_and_empty_folder(self):
        for choices in [("",),("1",""),("1","1","")]:
            self.assertIsNone(self.pick(*choices))
        self.pdf.rename(self.pdf.with_suffix(".txt"))
        self.assertIsNone(self.pick())

    def test_invalid_input_never_selects_another_row(self):
        for selection in [("0",),("../secret.pdf",),("1","0"),("1","1","0"),
                          ("1","1","1,1"),("1","1","3"),("1","1","-1")]:
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                self.pick(*selection)

    def test_missing_authorized_directory(self):
        from oremind.data.local import pick_pdf
        with self.assertRaises(ValueError):
            pick_pdf(None)

    def interact(self, answers):
        from oremind.data.local import menu
        out = io.StringIO()
        with patch("builtins.input",side_effect=answers), contextlib.redirect_stdout(out):
            menu(self.db,self.root)
        return out.getvalue()

    def test_only_selected_rows_pending(self):
        self.interact(["1","4","1","1","2","ADD","0"])
        result = self.db.find("paper",state="pending")
        self.assertEqual([v["id"] for v in result["items"]],[paper()[1]["id"]])
        self.assertEqual(self.db.find("lab")["total"],0)

    def test_preview_cancel(self):
        out = self.interact(["1","4","1","1","1，2","","0"])
        self.assertIn("48.00",out)
        self.assertIn("0.632",out)
        self.assertIn("口径",out)
        self.assertEqual(self.db.find("paper")["total"],0)

    def test_changed_after_preview_cancels_batch(self):
        def inputs():
            yield from ["1","4","1","1","1,2"]
            self.pdf.write_bytes(self.pdf.read_bytes()+b"\n")
            yield "ADD"
            yield "0"
        out = self.interact(inputs())
        self.assertIn("变化",out)
        self.assertEqual(self.db.find("paper")["total"],0)
