from contextlib import redirect_stderr,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from oreread.cli import main
from test_evidence import make_pdf


class LocalExport(unittest.TestCase):
    def test_multiple(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root=Path(d)
            f=root/"文 献 1.pdf"
            make_pdf(f)
            out=root/"generated"
            self.assertEqual(main(["export",str(f),str(root/"absent.pdf"),"-o",str(out),"--preview","--end","1"]),1)
            folder=next(out.iterdir())
            self.assertIn('"images":{"1"',(folder/"review.html").read_text(encoding="utf8"))
            self.assertEqual(main(["verify",str(folder),"--pdf",str(f)]),0)
            f.write_bytes(b"test")
            self.assertEqual(main(["verify",str(folder),"--pdf",str(f)]),1)
