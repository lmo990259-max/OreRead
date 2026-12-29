import unittest
from types import SimpleNamespace
from oreread.extraction import experiments
from oreread.grids import tables


class LayoutRegressions(unittest.TestCase):
    def test_symbol_headers(self):
        rows = [["产品名称","产率 / %","品位 Cu","/ % Zn","回收率 Cu","/ % Zn"],
                ["铜精矿","14.0","26.2","1.3","85.6","2.8"]]
        self.assertEqual([r["element"] for r in experiments(rows)], ["Cu", "Zn"])
        rows[0][3] = "g/t Zn"
        self.assertFalse(experiments(rows))

    def test_outside_page_rule(self):
        edges = [dict(top=y, x0=0, x1=200, orientation="h", width=200) for y in (-100, 180)]
        page=SimpleNamespace(edges=edges, bbox=(0,0,240,300), find_tables=lambda: [],
                             extract_text_lines=lambda **kw: [])
        self.assertEqual(tables(page), [])

    def test_no_vertical_rules(self):
        from io import BytesIO
        import pdfplumber
        from reportlab.pdfgen.canvas import Canvas
        data = BytesIO()
        c = Canvas(data)
        for j, text in enumerate(["Table 2. Two products", "Grade (%)   Recovery (%)",
                                  "Products   Yield (%)","Cu   Zn   Zn   Cu",
                                  "Bulk concentrate   20   5   8   90   70",
                                  "Tailings   80   1   3   10   30",
                                  "Raw ore   100   1.8   4   100   100"]):
            c.drawString(40,740-j*20,text)
        c.save()
        with pdfplumber.open(data) as doc:
            items=tables(doc.pages[0])
        self.assertEqual(len(items),1)
        got=experiments(items[0]["rows"])
        self.assertEqual(len(got),4)
        self.assertEqual(got[0]["recovery_pct"],"70")
        self.assertEqual(got[0]["product"],"Bulk concentrate")
