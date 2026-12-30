import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_evidence import make_pdf


class ReviewCase(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.paper=self.root/"paper.pdf"
        make_pdf(self.paper)

    def test_evidence_map(self):
        from oreread.review import collect
        data=collect(self.paper)
        self.assertEqual(data["source"]["pages"],[1,2])
        self.assertFalse(data["training_allowed"])
        self.assertGreater(len(data["records"]),4)
        for rec in data["records"]:
            self.assertTrue(rec["review_required"])
            self.assertFalse(rec["training_allowed"])
            loc=data["provenance"][rec["id"]]
            self.assertEqual(loc["page"],rec["page"])
            self.assertEqual(set(rec["values"]),set(loc["fields"]))
            self.assertEqual(set(rec["values"]),set(data["confidence"][rec["id"]]["fields"]))
        t=[r for r in data['records'] if r['kind']=='product' and r['values']['product']=='Tails'][0]
        loc=data['provenance'][t["id"]]
        self.assertEqual(loc["fields"]["condition.Test"]["row"],2)
        self.assertEqual(loc["fields"]["grade"]["column"],4)
        self.assertEqual(loc['printed_table'],'12')
        self.assertEqual(loc['fields']['grade']['raw'],"0.63")

    def test_replay(self):
        from oreread.review import collect
        a=collect(self.paper)
        b=collect(self.paper,1,1)
        self.assertEqual(a['records'],b['records'])
        self.assertEqual(a['provenance'],b['provenance'])
        with self.assertRaises(ValueError):
            collect(self.paper,2,1)
        with self.assertRaises(ValueError):
            collect(self.paper,1,3)

    def test_export(self):
        from oreread.export import export,verify
        from openpyxl import load_workbook
        d=export(self.paper,self.root/"out")
        for file in ['records.json','provenance.json','confidence.json','extraction_log.md',
                     'review.xlsx','review.html','manifest.json']:
            self.assertTrue((d/file).is_file())
        self.assertTrue(verify(d,self.paper))
        sheet=load_workbook(d/"review.xlsx",read_only=True)
        self.assertIn("产品指标",sheet.sheetnames)
        sheet.close()
        self.assertIn('0.75',(d/'review.html').read_text(encoding='utf8'))
        self.assertIn('回收率',(d/'extraction_log.md').read_text(encoding='utf8'))
        d2=export(self.paper,self.root/"out")
        self.assertNotEqual(d,d2)
        (d/"records.json").write_text('{}')
        with self.assertRaises(ValueError):
            verify(d)
        self.assertTrue(verify(d2))

    def test_untrusted_text(self):
        from oreread.export import export
        from reportlab.pdfgen.canvas import Canvas
        from openpyxl import load_workbook
        c=Canvas(str(self.paper))
        c.drawString(30,400,'=SHOULD_REMAIN_TEXT()</script><script>evil()</script> pH 5')
        c.save()
        d=export(self.paper,self.root/"out")
        self.assertNotIn("</script><script>evil",(d/"review.html").read_text(encoding="utf8"))
        book=load_workbook(d/"review.xlsx")
        self.assertFalse(any(c.data_type=="f" for s in book for r in s for c in r))
        book.close()
        self.assertIn("SHOULD_REMAIN_TEXT",(d/'provenance.json').read_text(encoding='utf8'))
