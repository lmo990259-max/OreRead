"""End-to-end regression tests, synthetic inputs only."""
import io
import json
from pathlib import Path
import tempfile
import unittest

from reportlab.pdfgen import canvas
from fastapi.testclient import TestClient

BASE = Path(__file__).resolve().parents[1]
SAMPLE = (BASE/"examples/OreRead-demo.pdf").read_bytes()


def grouped(broken=False, label="Dose", caption="Product study"):
    f=io.BytesIO()
    c=canvas.Canvas(f,pagesize=(600,480))
    c.setTitle("Synthetic multi-element test")
    c.setFont("Helvetica",10)
    c.drawString(30,452,"Table 3. "+caption)
    def row(y, texts, xs):
        for x,t in zip(xs,texts):
            c.drawCentredString(x,y,t)
    c.line(30,440,570,440)
    row(419,["Condition","Product","Yield/%"],[74,170,257])
    row(427,["Grade/%","Recovery/%"],[354,497])
    row(409,["Zn","Pb","Zn","Pb"],[320,388,460,534])
    c.line(30,400,570,400)
    for i in range(2):
        top=400-69*i
        row(top-35,[label+" "+str(15+10*i)+" g/t"],[74])
        for j,values in enumerate([
            ["Concentrate","20.0","8.0","4.0","80.0","40.0"],
            ["Tailing","80.0","0.5","1.5","20.0","60.0"],
            ["Feed","100.0","2.0","2.0","100.0","100.0"]]):
            row(top-15-j*20,values,[170,257,320,388,460,534])
        if not (broken and i==0):
            c.line(30,top-69,570,top-69)
    c.save()
    return f.getvalue()


class LayoutTests(unittest.TestCase):
    def extract(self,bad=False):
        from oreread.documents import Library
        from oreread.review import page_records
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"measure.pdf"
            p.write_bytes(grouped(bad))
            d=Library(p.parent).read(p.name,1,1,"evidence")
            return page_records(d["pages"][0],d["sha256"])

    def test_grouped_condition_and_elements(self):
        r=self.extract()
        products=[p for p in r["records"] if p["kind"]=="product"]
        self.assertEqual(len(products),8)
        for i,p in enumerate(products):
            v=p["values"]
            self.assertEqual(v["condition.Condition"],"Dose 15 g/t" if i<4 else "Dose 25 g/t")
            self.assertIn(v["element"],["Zn","Pb"])
            if v["product"]=="Concentrate":
                self.assertEqual(float(v["recovery_pct"]),80 if v["element"]=="Zn" else 40)

    def test_no_inheritance_across_missing_boundary(self):
        r=self.extract(True)
        self.assertFalse(any(p["kind"]=="product" and p["values"].get("condition.Condition") for p in r["records"]))


class WebTests(unittest.TestCase):
    def setUp(self):
        from oremind.web import create_app
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.app=create_app(self.base)
        self.c=TestClient(self.app,base_url="http://127.0.0.1")
        self.c.headers.update({"X-OreMind": "local"})

    def upload(self,b=SAMPLE,name="demo.pdf"):
        r=self.c.post("/api/papers",files={"file":(name,b,"application/pdf")})
        self.assertEqual(r.status_code,200,r.text[:180])
        return r.json()["id"]

    def test_dedup_library_and_reopen(self):
        key=self.upload()
        self.assertEqual(self.upload(name="copy.pdf"),key)
        self.assertEqual(len(self.c.get("/api/papers").json()),1)
        r=self.c.get("/api/papers/"+key+"/1").json()
        self.assertTrue(r["records"])
        self.assertFalse(r["training_allowed"])
        self.assertNotIn(str(self.base),json.dumps(r))
        self.assertEqual(self.c.get("/api/papers/"+key+"/1/preview").headers["content-type"],"image/png")
        self.assertEqual(self.c.get("/api/papers/"+key+"/99").status_code,422)
        from oremind.web import create_app
        c=TestClient(create_app(self.base),base_url="http://127.0.0.1")
        self.assertEqual(c.get("/api/papers",headers={"X-OreMind":"local"}).json()[0]["id"],key)

    def test_upload_guard(self):
        for filename,payload in [("x.txt",SAMPLE),("demo.pdf",b"not PDF"),("../bad.pdf",SAMPLE)]:
            self.assertEqual(self.c.post("/api/papers",files={"file":(filename,payload)}).status_code,422)
        self.assertFalse(self.c.get("/api/papers").json())

    def test_origin_guard(self):
        self.assertEqual(self.c.get("/api/papers",headers={"Host":"evil.invalid"}).status_code,403)
        self.assertEqual(self.c.get("/api/papers",headers={"Origin":"https://evil.invalid"}).status_code,403)
        self.assertEqual(self.c.get("/api/papers",headers={"X-OreMind":""}).status_code,403)

    def test_review(self):
        url="/api/papers/"+self.upload()+"/1"
        a=self.c.get(url).json()
        ids=[p["id"] for p in a["records"][:2]]
        body=dict(ids=ids,stage="A",analyte="Au",value=3,unit="g/t",source="source A",complete=True)
        res=self.c.post(url+"/verify",json=body)
        self.assertEqual(res.status_code,200,res.text[:200])
        self.assertAlmostEqual(res.json()["result"]["products"][0]["recovery_pct"],80)
        self.assertEqual(self.c.post(url+"/verify",json=dict(body,analyte="Ag")).status_code,422)
        self.assertNotIn("rounding",res.json()["result"]["products"][0])
        r=self.c.post(url+"/verify",json=dict(body,feed_text="3.00"))
        self.assertEqual(r.status_code,200,r.text[:200])
        self.assertTrue(r.json()["result"]["products"][0]["rounding"]["compatible"])
        self.assertEqual(self.c.post(url+"/verify",json=dict(body,feed_text="4")).status_code,422)

    def test_bad_balance_needs_review(self):
        url="/api/papers/"+self.upload(grouped(),"groups.pdf")+"/1"
        products=self.c.get(url).json()["records"]
        ids=[p["id"] for p in products if p["kind"]=="product" and p["values"]["element"]=="Zn"][:2]
        inp=dict(ids=ids,stage="Dose 15 g/t",analyte="Zn",value=3,feed_text="3.00",
                 unit="%",source="deliberate mismatch",complete=True)
        r=self.c.post(url+"/verify",json=inp)
        self.assertEqual(r.status_code,200,r.text[:220])
        out=r.json()
        self.assertFalse(out["result"]["products"][0]["rounding"]["compatible"])
        self.assertTrue(out["review_required"])
        self.assertFalse(out["training_allowed"])
        self.assertEqual(out["provenance.json"]["feed_text"],"3.00")

    def test_search(self):
        self.upload()
        self.upload(grouped(),"second.pdf")
        matches=self.c.get("/api/search",params={"q":"Concentrate"}).json()
        self.assertGreaterEqual(len({x["id"] for x in matches}),2)
        self.assertFalse(self.c.get("/api/search",params={"q":"' OR 1=1"}).json())

    def test_page_comparison(self):
        a=self.upload()
        b=self.upload(grouped(),"second.pdf")
        picks=[dict(id=a,page=1),dict(id=b,page=1)]
        r=self.c.post("/api/compare",json=picks)
        self.assertEqual(r.status_code,200,r.text[:200])
        out=r.json()
        self.assertFalse(out["training_allowed"])
        self.assertEqual([p["id"] for p in out["pages"]],[a,b])
        self.assertEqual(len(out["pages"][1]["products"]),8)
        self.assertTrue(out["pages"][0]["products"][0]["locator"]["row"])
        self.assertEqual(out["pages"][1]["products"][0]["values"]["element"],"Zn")
        self.assertIn("condition.Condition",out["pages"][1]["products"][0]["values"])
        self.assertFalse(out["aggregated"])
        for invalid in [picks[:1],picks*3,[picks[0]]*2,[picks[0],dict(id=b,page=8)]]:
            self.assertEqual(self.c.post("/api/compare",json=invalid).status_code,422)

    def test_calculation(self):
        x=json.loads((BASE/"examples/cases.json").read_text("utf8"))["current_efficiency"]
        r=self.c.post("/api/calc/current_efficiency",json=x)
        self.assertEqual(r.status_code,200)
        self.assertAlmostEqual(r.json()["result"]["current_efficiency_pct"],89.97654,places=4)

    def test_vision(self):
        d=json.loads((BASE/"examples/vision/calls.json").read_text("utf8"))["xrd_peaks"]["data"]
        raw=(BASE/"examples/vision/peaks.png").read_bytes()
        r=self.c.post("/api/vision/xrd_peaks",files={"file":("x.png",raw)},data={"params":json.dumps(d)})
        self.assertEqual(r.status_code,200,r.text[:200])
        self.assertEqual(len(r.json()["result"]["peaks"]),2)
        self.assertFalse(list(self.base.rglob("*.png")))

    def test_bench_and_frozen_scope(self):
        r=self.c.get("/api/bench").json()
        self.assertFalse(r["training_allowed"])
        self.assertTrue(r["synthetic"])
        self.assertGreater(r["expected"],0)
        self.assertNotIn("missing", r)
        self.assertNotIn("unmatched_predictions",r)
