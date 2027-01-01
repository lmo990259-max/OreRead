"""Use a fresh temporary store for each workflow. No private records or training writes."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]/"examples"


def samples():
    return json.loads((ROOT/"data.json").read_text(encoding="utf8"))


def paper(**edits):
    from oremind.data import paper_rows
    return paper_rows(ROOT,dict(samples()["paper"],**edits))


def lab(d=None):
    from oremind.data import lab_rows
    return lab_rows(d or samples()["lab"])


def new_store(path):
    from oremind.data.store import Store
    db = Store(path)
    db.initialize()
    return db


class SourceTests(unittest.TestCase):
    def test_paper_has_original_and_normalized_assay(self):
        c,t = paper()
        self.assertEqual(c["origin"],"paper")
        self.assertEqual(c["measurements"]["grade"]["raw"],"48.00")
        self.assertEqual(c["measurements"]["grade"]["unit"],"g/t")
        self.assertAlmostEqual(c["measurements"]["grade"]["grade_pct"],.0048)
        self.assertEqual(c["locator"]["page"],1)
        self.assertEqual(c["locator"]["printed_table"],"1")
        self.assertEqual(c["conditions"],{"Test":"A"})
        self.assertIn("unknown_basis",c["flags"])
        self.assertNotEqual(c["id"],t["id"])
        self.assertFalse(c["training_allowed"])

    def test_stale_or_partial_source_rejected(self):
        a,b = samples()["paper"]["record_ids"]
        for edits in (dict(file="../OreRead-demo.pdf"),dict(sha256="0"*64),
                      dict(record_ids=[a,a]),dict(record_ids=[a[:-1]+"3"]),dict(record_ids=["missing"])):
            with self.subTest(edits=edits),self.assertRaises(ValueError):
                paper(**edits)

    def test_lab_uses_original_unit_of_replication(self):
        v = samples()["lab"]
        v["runs"][0]["metrics"]["Cu grade"]["readings"]=[23,25]
        rows = lab(v)
        self.assertEqual(len(rows),9)
        self.assertTrue(all(r["origin"]=="lab" for r in rows))
        m = rows[0]["measurements"]["Cu grade"]
        self.assertEqual(m["raw"],[23,25])
        self.assertEqual(m["grade_pct"],24)
        self.assertEqual(rows[0]["locator"]["unit_id"],v["runs"][0]["unit_id"])
        self.assertEqual(rows[0]["condition_units"],{"PAX":"g/t"})

    def test_lab_checks_source_and_units(self):
        for k in ("missing","duplicate","badunit","mixed","extra"):
            d = samples()["lab"]
            first = d["runs"][0]
            if k=="missing":
                first["metrics"]["Cu grade"]["readings"]=[None]
            elif k=="duplicate":
                first["unit_id"]=d["runs"][1]["unit_id"]
            elif k=="badunit":
                first["metrics"]["Cu grade"]["unit"]="g/t"
            elif k=="mixed":
                first["study"]="other"
            else:
                first["approved"]=True
            with self.subTest(k=k),self.assertRaises(ValueError):
                lab(d)


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = new_store(self.root)
        self.rows = lab()
        self.key = self.rows[0]["id"]

    def decide(self,action="approve",rev=1):
        return self.db.decide("lab",self.key,rev,action,"test reviewer","synthetic workflow check")

    def test_duplicate_import_is_idempotent(self):
        self.db.stage(self.rows)
        self.decide()
        self.db.stage(lab())
        self.assertEqual(self.db.find("lab")["total"],9)
        self.assertEqual(self.db.find("lab",state="approved")["total"],1)
        self.assertEqual(len(self.db.history("lab",self.key)["versions"]),1)

    def test_never_mix_sources(self):
        self.db.stage(self.rows)
        self.db.stage(paper())
        self.assertEqual(self.db.find("paper")["total"],2)
        self.assertEqual(self.db.find("lab",limit=3,offset=8)["total"],9)
        self.assertEqual(self.db.find("lab",term="PAX")["total"],9)
        self.assertEqual(self.db.find("paper",term="Concentrate")["total"],1)
        self.assertEqual(self.db.find("lab",term="Concentrate")["total"],0)
        with self.assertRaises(ValueError):
            self.db.history("paper",self.key)
        with self.assertRaises(ValueError):
            self.db.stage([self.rows[0],paper()[0]])

    def test_export_requires_explicit_review(self):
        self.db.stage(self.rows)
        with self.assertRaises(ValueError):
            self.db.export("lab",{self.key:1})
        self.decide()
        result = self.db.export("lab",{self.key:1})
        self.assertFalse(result["training_allowed"])
        self.assertEqual(len(result["records"]),1)
        self.assertNotIn("test reviewer",json.dumps(result))
        for origin,selection in [("paper",{self.key:1}),("lab",{}),
                                 ("lab",{self.key:1,self.rows[1]["id"]:1}),("lab",{self.key:2})]:
            with self.subTest(selection=selection),self.assertRaises(ValueError):
                self.db.export(origin,selection)

    def test_revision_is_fresh_review_and_preserves_history(self):
        self.db.stage(self.rows)
        self.decide()
        raw = samples()["lab"]
        raw["runs"][0]["metrics"]["Cu recovery"]["readings"]=[75]
        amended = lab(raw)
        self.assertEqual(amended[0]["id"],self.key)
        with self.assertRaises(ValueError):
            self.db.stage(amended)
        self.db.stage(amended,{self.key:1})
        versions = self.db.history("lab",self.key)["versions"]
        self.assertEqual([v["state"] for v in versions],["pending","approved"])
        self.assertEqual(versions[1]["record"]["measurements"]["Cu recovery"]["raw"],[72])
        for rev in [1,2]:
            with self.assertRaises(ValueError):
                self.db.export("lab",{self.key:rev})
        with self.assertRaises(ValueError):
            self.decide(rev=1)
        self.decide(rev=2)
        self.assertEqual(self.db.export("lab",{self.key:2})["records"][0]["revision"],2)

    def test_second_writer_cannot_reuse_an_old_review(self):
        self.db.stage(self.rows)
        self.decide()
        self.decide("revoke")
        with self.assertRaises(ValueError):
            self.db.export("lab",{self.key:1})
        with self.assertRaises(ValueError):
            self.decide("approve")
        self.assertEqual(len(self.db.history("lab",self.key)["versions"][0]["decisions"]),2)

    def test_reject_is_not_an_approval(self):
        self.db.stage(self.rows)
        self.decide("reject")
        with self.assertRaises(ValueError):
            self.db.export("lab",{self.key:1})
        self.assertEqual(self.db.find("lab",state="rejected")["total"],1)

    def test_batch_conflict_rolls_back(self):
        self.db.stage(self.rows[:1])
        raw = samples()["lab"]
        raw["runs"][0]["metrics"]["Cu recovery"]["readings"]=[75]
        with self.assertRaises(ValueError):
            self.db.stage(lab(raw)[::-1])
        self.assertEqual(self.db.find("lab")["total"],1)

    def test_blank_reviewer_and_reason_refused(self):
        self.db.stage(self.rows)
        for who,note in [("","x"),("someone"," ")]:
            with self.assertRaises(ValueError):
                self.db.decide("lab",self.key,1,"approve",who,note)

    def test_must_not_create_db_from_read(self):
        from oremind.data.store import Store
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                Store(Path(tmp)).find("paper")
            self.assertEqual(list(Path(tmp).iterdir()),[])


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def session(self,modules,expected,store,key):
        exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
        args = ["--modules",modules,"--data-root",str(store)]
        if "read" in modules:
            args.extend(["--root",str(ROOT)])
        before = {p.name:p.read_bytes() for p in store.iterdir()}
        async with stdio_client(StdioServerParameters(command=str(exe),args=args)) as (r,w):
            async with ClientSession(r,w) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                names = {t.name for t in tools}
                self.assertEqual(len(tools),expected)
                self.assertTrue(all(t.annotations.readOnlyHint and not t.annotations.openWorldHint for t in tools))
                self.assertNotIn("data_approve",names)
                self.assertEqual("data_from_pdf" in names,"read" in modules)
                self.assertEqual("data_from_lab" in names,"lab" in modules)
                calls = {"data_list":{"origin":"lab"},"data_history":{"origin":"lab","id":key},
                         "data_export":{"origin":"lab","selection":{key:1}},
                         "data_from_lab":samples()["lab"],"data_from_pdf":samples()["paper"]}
                for name,data in calls.items():
                    if name not in names:
                        continue
                    out = await client.call_tool(name,{"data":data})
                    self.assertFalse(out.isError,str(out.content)[:240])
                    self.assertFalse(out.structuredContent["training_allowed"])
                for data in ({"origin":"paper","selection":{key:1}},
                             {"origin":"lab","selection":{key:2}},{"origin":"lab","selection":{key:1},"approved":True}):
                    out = await client.call_tool("data_export",{"data":data})
                    self.assertTrue(out.isError)
        self.assertEqual(before,{p.name:p.read_bytes() for p in store.iterdir()})

    async def test_read_only_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = new_store(Path(tmp))
            row = lab()[0]
            db.stage([row])
            db.decide("lab",row["id"],1,"approve","test","simulated on synthetic data")
            await self.session("data",3,Path(tmp),row["id"])
            await self.session("read,calc,vision,bench,knowledge,electro,flow,lab,data",41,Path(tmp),row["id"])
