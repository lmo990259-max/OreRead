"""Adjacent pages with explicit continuation captions. Every layout is synthetic."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook
from reportlab.pdfgen.canvas import Canvas

from oremind.knowledge import Filters, lookup, scan
from oremind.library import LibraryIndex
from oreread.documents import Library
from oreread.review import collect, page_records
from oreread.export import workbook


HEAD = ["Test", "PAX dose (g/t)", "Product", "Yield %", "Cu grade %", "Cu recovery %"]
FIRST = [["A", "12", "Concentrate", "10", "18", "85"],
         ["A", "12", "Tailings", "90", "0.35", "15"]]
SECOND = [["B", "36", "Concentrate", "20", "15", "92"],
          ["B", "36", "Tailings", "80", "0.25", "8"]]


def continued(caption="Table 12 (continued)", follow=None, delta=0, shift=0,
              first=None, second_y=550, gap=False):
    out = BytesIO()
    c = Canvas(out, pagesize=(580,600), invariant=1)
    c.setTitle("Synthetic multi-page product table")

    def draw(title, top, rows, offsets, widths):
        c.setFont("Helvetica",9)
        pos = [25,76,176,289,355+widths,443,546]
        pos = [p+offsets for p in pos]
        c.drawString(pos[0],top+10,title)
        for x in pos:
            c.line(x,top,x,top-24*len(rows))
        for i in range(len(rows)+1):
            y=top-24*i
            c.line(pos[0],y,pos[-1],y)
            if i<len(rows):
                for j,cell in enumerate(rows[i]):
                    c.drawCentredString((pos[j]+pos[j+1])/2,y-15,cell)
        c.showPage()

    draw("Table 12. Effect of test conditions",125,first or [HEAD,*FIRST],0,0)
    if gap:
        c.drawString(24,405,"An unrelated intervening page.")
        c.showPage()
    draw(caption,second_y,follow or SECOND,shift,delta)
    c.save()
    return out.getvalue()


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "trial.pdf"
        self.path.write_bytes(continued())

    def records(self,**kw):
        self.path.write_bytes(continued(**kw))
        return collect(self.path)

    def follow(self,**kw):
        return [r for r in self.records(**kw)["records"] if r["page"]>1 and r["kind"]=="product"]

    def test_two_pages_one_header_original_coordinates(self):
        data = collect(self.path)
        found = [r for r in data["records"] if r["page"]==2 and r["kind"]=="product"]
        self.assertEqual(len(found),2)
        row = found[0]
        self.assertEqual(row["values"]["condition.Test"],"B")
        self.assertEqual(row["values"]["recovery_pct"],"92")
        loc = data["provenance"][row["id"]]
        self.assertEqual((loc["page"],loc["row"],loc["header_page"]),(2,1,1))
        self.assertEqual(loc["fields"]["element"]["page"],1)
        self.assertEqual(loc["fields"]["grade"]["row"],1)
        self.assertEqual(loc["source_headers"][0][2],"Product")
        self.assertIn("continued_header",data["confidence"][row["id"]]["flags"])
        self.assertEqual(data["tables"][1]["rows"][0], SECOND[0])
        self.assertEqual(len(data["tables"][1]["rows"]),2)
        self.assertFalse(row["training_allowed"])

    def test_one_page_never_reads_outside_requested_range(self):
        out = collect(self.path,2,2)
        self.assertFalse(any(r["kind"]=="product" for r in out["records"]))
        self.assertTrue(any("续表" in i["reason"] for i in out["issues"]))
        lib = Library(self.root)
        p = lib.read("trial.pdf",2,1,"evidence")["pages"][0]
        self.assertFalse(p["tables"][0]["experiments"])
        pages = lib.read("trial.pdf",1,2,"evidence")
        t = pages["pages"][1]["tables"][0]
        self.assertEqual(t["candidate_count"],2)
        self.assertEqual(t["header_source"]["page"],1)
        self.assertEqual(t["header_source"]["printed_table"],"12")
        extended = page_records(pages["pages"][1],pages["sha256"])
        short = page_records(p,pages["sha256"])
        self.assertFalse(set(extended["provenance"]) & set(short["provenance"]))

    def test_match_requires_caption_number_and_geometry(self):
        for kw in (dict(caption="Table 13 (continued)"),dict(caption="Table 12. A second trial"),
                   dict(caption="Table 12 shows the continued testing results"),dict(caption=""),
                   dict(delta=14),dict(gap=True),dict(second_y=246),
                   dict(first=[HEAD,*FIRST,HEAD,*FIRST])):
            self.assertFalse(self.follow(**kw),kw)
        for label in ("Table 12. Cont.", "Table 12 (continued)", "Table 12. Continued"):
            self.assertEqual(len(self.follow(caption=label,shift=4)),2,label)

    def test_chinese_markers_and_evidence(self):
        from oreread.continuation import continuation_number
        for title in ("续表 12", "表 12（续）", "表12 (续表)", "Table 12. Cont."):
            self.assertEqual(continuation_number(title),"12")
        for title in ("表12所示", "表 12 续流试验", "续表 12 中的数字", "Table 12a continues testing"):
            self.assertIsNone(continuation_number(title))
        data=self.records()
        dose=next(r for r in data["records"] if r["kind"]=="reagent" and r["page"]==2)
        loc=data["provenance"][dose["id"]]
        self.assertEqual(loc["fields"]["reagent"]["page"],1)
        self.assertEqual(loc["row"],1)
        self.assertIn("PAX dose",loc["quote"])
        self.assertIn("36",loc["quote"])

    def test_no_previous_dose_or_id_imported(self):
        empty = [["","",*r[2:]] for r in SECOND]
        data = self.records(follow=empty)
        rows = [r for r in data["records"] if r["page"]==2]
        self.assertFalse(any(r["kind"] in ("product","reagent") for r in rows))
        partial = [r for r in rows if r["kind"]=="partial"]
        self.assertEqual(len(partial),2)
        self.assertFalse(partial[0]["values"]["condition.Test"])

    def test_repeated_header_always_wins(self):
        other = HEAD[:4]+["Ag grade g/t","Ag recovery %"]
        data = self.records(follow=[other,*SECOND])
        rows = [r for r in data["records"] if r["page"]==2 and r["kind"]=="product"]
        self.assertEqual([r["values"]["element"] for r in rows],["Ag","Ag"])
        self.assertNotIn("continued_header",data["confidence"][rows[0]["id"]]["flags"])

    def test_web_and_whole_pdf_use_identical_ids_and_header_pages(self):
        lib = LibraryIndex(self.root/"library")
        raw = self.path.read_bytes()
        key = lib.import_pdf(self.path.name,raw)["id"]
        hit = lookup([(self.path.name,scan(raw))],Filters(question="PAX 36 g/t 铜精矿回收率"))
        self.assertEqual(hit["total"],1)
        self.assertIn("92%",hit["answer"])
        self.assertIn("表头",hit["answer"])
        loc=hit["hits"][0]["locator"]
        self.assertEqual(loc["header_page"],1)
        page = lib.page(key,2)
        self.assertEqual(page["provenance"][hit["answer_id"]]["header_page"],1)
        book=BytesIO()
        workbook(collect(self.path),book)
        wb=load_workbook(book)
        rows=list(wb["产品指标"].values)
        self.assertEqual(rows[3][0],2)
        self.assertIn("第 1 页",rows[3][-2])
        self.assertEqual(list(wb["原始分列"].values)[4][4].split(" | ")[0],"B")
        wb.close()


class ContinuationProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_knowledge_and_balance_agree_on_header_scope(self):
        import os
        import sys
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "continuation.pdf"
            path.write_bytes(continued())
            exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
            args = StdioServerParameters(command=str(exe),args=["--modules","read,calc,knowledge","--root",d])
            async with stdio_client(args) as (r,w):
                async with ClientSession(r,w) as c:
                    await c.initialize()
                    async def ok(name, **kw):
                        reply = await c.call_tool(name,kw)
                        self.assertFalse(reply.isError,str(reply.content)[:200])
                        self.assertFalse(reply.structuredContent["training_allowed"])
                        return reply.structuredContent
                    q = dict(file=path.name,page=2)
                    plain = await ok("review_evidence",**q)
                    self.assertFalse([v for v in plain["records"] if v["kind"]=="product"])
                    full = await ok("review_evidence", **q, include_previous_header=True)
                    ids = [v["id"] for v in full["records"] if v["kind"]=="product"]
                    self.assertEqual(len(ids),2)
                    query = await ok("knowledge_search",data=dict(files=[path.name],question="PAX 36 g/t 铜精矿回收率"))
                    self.assertEqual(query["answer_id"],ids[0])
                    self.assertEqual(query["hits"][0]["locator"]["header_page"],1)
                    selection = dict(**q,record_ids=ids,analyte="Cu",stage="synthetic test B",
                                     feed_grade={"value":3.2,"unit":"%","source":"synthetic feed assay"},
                                     complete=True)
                    default = await c.call_tool("verify_pdf_balance",{"data":selection})
                    self.assertTrue(default.isError)
                    validated = await ok("verify_pdf_balance",data=dict(**selection,include_previous_header=True))
                    self.assertEqual(validated["provenance.json"]["pdf"]["ids"],ids)
                    self.assertEqual(validated["result"]["products"][0]["recovery_pct"],93.75)
            self.assertEqual(list(path.parent.iterdir()),[path])
