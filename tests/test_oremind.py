"""Integration tests on synthetic resources only, via installed stdio entry points."""
import asyncio
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE = Path(__file__).resolve().parents[1]
READ = set("read_paper extract_tables extract_reagents extract_experiments extract_passages review_evidence check_mass_balance check_metal_balance batch_process".split())
CALC = set("metal_balance residue_leaching solution_decrease cathode_recovery current_efficiency specific_energy check_oreread_row".split())
VISION = set("digitize_curve calibrated_points nyquist_trace xrd_peaks sem_lengths".split())
PDF = "OreRead-demo.pdf"


def request(ids):
    return dict(file=PDF, page=1, record_ids=ids, stage="synthetic test A", analyte="Au",
                feed_grade=dict(value=3.0,unit="g/t",source="synthetic feed assay A"), complete=True)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        from oremind.bridge import link_products
        from oreread.review import page_records
        from oreread.documents import Library
        data=Library(BASE/"examples").read(PDF,1,1,"evidence")
        self.page=page_records(data["pages"][0], data["sha256"])
        self.ids=[r["id"] for r in self.page["records"][:2]]
        self.params=request(self.ids)
        self.link=link_products
        self.digest=data["sha256"]

    def call(self):
        from oremind.bridge import Selection
        return self.link(Selection.model_validate(self.params),self.page,self.digest)

    def test_trace(self):
        result=self.call()
        self.assertAlmostEqual(result["result"]["products"][0]["recovery_pct"],80)
        self.assertEqual(result["provenance.json"]["pdf"]["sha256"],self.digest)
        self.assertEqual(result["provenance.json"]["pdf"]["ids"], self.ids)
        self.assertTrue(result["warnings"])
        self.assertFalse(result["training_allowed"])

    def test_selection_guards(self):
        for patch in ({"record_ids":[self.ids[0]]*2},{"record_ids":["stale"]},{"analyte":"Zn"},
                      {"feed_grade":{"value":0,"unit":"%","source":"x"}},{"page":0},
                      {"feed_grade":{"value":3.0,"unit":"g/t"}},{"complete":True,"record_ids":self.ids[:1]}):
            with self.subTest(patch=patch):
                self.params=dict(request(self.ids),**patch)
                with self.assertRaises(ValueError):
                    self.call()

    def test_identity_and_unit_guards(self):
        original=copy.deepcopy(self.page)
        for field,value in [("table",4),("row",2)]:
            with self.subTest(field=field):
                self.page=copy.deepcopy(original)
                self.page["provenance"][self.ids[1]][field]=value
                with self.assertRaises(ValueError):
                    self.call()
        for field,value in [("condition.Test","B"),("element","Ag"),("basis","other"),("grade","<2.3")]:
            with self.subTest(field=field):
                self.page=copy.deepcopy(original)
                self.page["records"][1]["values"][field]=value
                with self.assertRaises(ValueError):
                    self.call()
        self.page=copy.deepcopy(original)
        self.page["records"][1]["units"]["grade"]="mg/L"
        with self.assertRaises(ValueError):
            self.call()

    def test_partial_selection_has_no_closure(self):
        self.params.update(complete=False,record_ids=self.ids[:1])
        self.assertIsNone(self.call()["result"]["mass_gap_pp"])

    def test_no_mismatched_source(self):
        self.digest="0"*64
        with self.assertRaises(ValueError):
            self.call()


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def session(self, flags, expected, run=False):
        exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
        server=StdioServerParameters(command=str(exe),args=list(map(str,flags)))
        async with stdio_client(server) as (r,w):
            async with ClientSession(r,w) as c:
                init=await c.initialize()
                self.assertEqual(init.serverInfo.name, "OreMind")
                from oremind import __version__
                self.assertEqual(init.serverInfo.version, __version__)
                tools=(await c.list_tools()).tools
                self.assertEqual({t.name for t in tools},expected)
                self.assertEqual(len(tools),len(expected))
                self.assertTrue(all(t.annotations.readOnlyHint and not t.annotations.openWorldHint for t in tools))
                if "knowledge_search" in expected:
                    args = {"files":[PDF], "question":"A组金精矿回收率"}
                    res = await c.call_tool("knowledge_search", {"data":args})
                    self.assertFalse(res.isError, str(res.content)[:230])
                    self.assertIn("80.00%", res.structuredContent["answer"])
                    self.assertFalse(res.structuredContent["training_allowed"])
                    self.assertEqual(res.structuredContent["papers"][0]["name"], PDF)
                    for bad in [["../"+PDF], [PDF, PDF], [], ["missing.pdf"]]:
                        r = await c.call_tool("knowledge_search", {"data":{"files":bad}})
                        self.assertTrue(r.isError)
                if "bench_report" in expected:
                    report = await c.call_tool("bench_report", {})
                    self.assertFalse(report.isError)
                    self.assertTrue(report.structuredContent["synthetic"])
                    self.assertFalse(report.structuredContent["training_allowed"])
                    bad = await c.call_tool("bench_validate", {"dataset":"private"})
                    self.assertTrue(bad.isError)
                if run:
                    await asyncio.wait_for(self.exercise(c),timeout=90)

    async def exercise(self,c):
        async def call(name,args):
            out=await c.call_tool(name,args)
            self.assertFalse(out.isError,str(out.content)[:250])
            result=out.structuredContent
            self.assertFalse(result["training_allowed"])
            self.assertTrue(result["review_required"])
            print("PASS", name)
            return result
        for name in sorted(READ-{"review_evidence","check_mass_balance","check_metal_balance","batch_process"}):
            await call(name,dict(file=PDF,start_page=1,page_count=1))
        await call("batch_process",dict(files=[PDF]))
        prod=[dict(product="C",yield_pct=5),dict(product="T",yield_pct=95)]
        await call("check_mass_balance",dict(products=prod))
        await call("check_metal_balance",dict(test="A",stage="closed",element="Au",unit="g/t",feed_grade=3,
            products=[dict(p,grade=g) for p,g in zip(prod,[48,.632])]))
        e=await call("review_evidence",dict(file=PDF,page=1))
        ids=[r["id"] for r in e["records"][:2]]
        v=await call("verify_pdf_balance",dict(data=request(ids)))
        self.assertAlmostEqual(v["result"]["products"][0]["recovery_pct"],80)
        for name,d in json.loads((BASE/"examples/cases.json").read_text("utf8")).items():
            await call(name,{"data":d})
        for name,d in json.loads((BASE/"examples/vision/calls.json").read_text("utf8")).items():
            await call(name,d)
        for tool,d in [("read_paper",dict(file="../"+PDF)),
                       ("verify_pdf_balance",{"data":dict(request(ids),file="../"+PDF)}),
                       ("verify_pdf_balance",{"data":dict(request(ids),record_ids=[ids[0],"wrong"])})]:
            self.assertTrue((await c.call_tool(tool,d)).isError)

    async def test_knowledge_server(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            doc = base/PDF
            shutil.copy2(BASE/"examples"/PDF, doc)
            standalone = {"knowledge_search"}
            await self.session(["--modules","knowledge","--root",base], standalone)
            await self.session(["--modules","read,calc,vision,bench,knowledge","--root",base],
                               READ|CALC|VISION|standalone|{"bench_validate","bench_report","verify_pdf_balance"})
            self.assertEqual(list(base.iterdir()),[doc])
            self.assertEqual(doc.read_bytes(),(BASE/"examples"/PDF).read_bytes())

    async def test_public_bench_server(self):
        bench={"bench_validate","bench_report"}
        await self.session(["--modules","bench"],bench)
        await self.session(["--modules","read,calc,vision,bench","--root",BASE/"examples"],
                           READ|CALC|VISION|bench|{"verify_pdf_balance"})

    async def test_complete_server(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            shutil.copy2(BASE/"examples"/PDF,base/PDF)
            shutil.copytree(BASE/"examples/vision",base/"charts")
            before={p.relative_to(base):p.read_bytes() for p in base.rglob("*") if p.is_file()}
            await self.session(["--root",base,"--image-root",base/"charts"],READ|CALC|VISION|{"verify_pdf_balance"},True)
            after={p.relative_to(base):p.read_bytes() for p in base.rglob("*") if p.is_file()}
            self.assertEqual(before,after)

    async def test_restricted_modules(self):
        await self.session(["--modules","calc"], CALC)
        await self.session(["--modules","read","--root",BASE/"examples"], READ)
        await self.session(["--modules","vision","--root",BASE/"examples/vision"], VISION)
