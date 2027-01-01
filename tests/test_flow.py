"""Synthetic circuit tests. Inputs are written as standalone MCP requests."""
import json
import math
import os
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1] / "examples"


def request(name="flow_balance"):
    return json.loads((ROOT / "flow.json").read_text("utf8"))[name]["data"]


def audit(d):
    from oremind.flow import balance
    return balance(d)


def solve(d):
    from oremind.flow import solve as run
    return run(d)


def pdf(d):
    from oremind.flow import verify_pdf
    return verify_pdf(ROOT, d)


class CircuitTests(unittest.TestCase):
    def test_external_boundary_counts_only_final_products(self):
        d = request()
        raw = audit(d)
        self.assertEqual(d, request())
        self.assertTrue(raw["review_required"])
        self.assertFalse(raw["training_allowed"])
        self.assertEqual(raw["provenance.json"]["input"]["streams"][4]["source"],
                         d["streams"][4]["source"])
        r = raw["result"]
        self.assertTrue(r["balanced"])
        o = r["overall"]
        self.assertEqual(set(o["outputs"]),{"reject","final_conc"})
        self.assertEqual(o["mass"]["input"],100)
        self.assertEqual(o["mass"]["output"],100)
        self.assertEqual(r["recycle_load_pct"],{"middling":25})
        c = o["outputs"]["final_conc"]
        self.assertAlmostEqual(c["yield_pct"],25)
        self.assertAlmostEqual(c["recovery_pct"]["Cu"],700/9)
        self.assertAlmostEqual(c["recovery_pct"]["Au"],50)
        self.assertAlmostEqual(o["components"]["Au"]["input"],.0003)
        self.assertAlmostEqual(o["components"]["Cu"]["input"],1.35)

    def test_stage_basis(self):
        r = audit(request())["result"]["stages"]
        self.assertEqual(r["rougher"]["mass"]["input"],125)
        self.assertAlmostEqual(r["rougher"]["outputs"]["rough_conc"]["recovery_pct"]["Cu"],80)
        c = r["cleaner"]["outputs"]["final_conc"]
        self.assertAlmostEqual(c["recovery_pct"]["Cu"],87.5)
        self.assertAlmostEqual(c["recovery_pct"]["Au"],60)
        self.assertAlmostEqual(c["yield_pct"],50)

    def test_overall_closure_cannot_hide_stage_error(self):
        d = request()
        d["streams"][4]["mass"] = 28
        r = audit(d)
        self.assertTrue(r["result"]["overall"]["balanced"])
        self.assertFalse(r["result"]["balanced"])
        self.assertAlmostEqual(r["result"]["stages"]["cleaner"]["mass"]["gap_pp"],6)
        self.assertTrue(any("cleaner" in w for w in r["warnings"]))

    def test_orecalc_agrees_for_exits(self):
        from orecalc.engine import calculate
        r = audit(request())["result"]["overall"]
        ref = calculate("metal_balance",dict(run="test",stage="all",analyte="Au",
            feed_grade={"value":3,"unit":"g/t"},complete=True,
            products=[dict(name="C",yield_pct={"value":25,"unit":"%"},
                           grade={"value":6,"unit":"mg/kg"}),
                      dict(name="T",yield_pct={"value":75,"unit":"%"},
                           grade={"value":2,"unit":"mg/kg"})]))
        self.assertAlmostEqual(r["outputs"]["final_conc"]["recovery_pct"]["Au"],
                               ref["result"]["products"][0]["recovery_pct"])

    def test_missing_assay_does_not_become_zero(self):
        d = request()
        d["streams"][4]["grades"]["Cu"] = None
        record = audit(d)
        self.assertEqual(record["status"],"insufficient")
        r = record["result"]
        self.assertIsNone(r["balanced"])
        self.assertIsNone(r["stages"]["rougher"]["outputs"]["rough_conc"]["recovery_pct"]["Cu"])
        self.assertIsNone(r["stages"]["cleaner"]["components"]["Cu"]["output"])
        self.assertTrue(r["overall"]["balanced"])
        self.assertTrue(r["stages"]["cleaner"]["components"]["Au"]["within_tolerance"])
        self.assertTrue(any("middling" in w and "Cu" in w for w in record["warnings"]))

    def test_no_division_by_zero(self):
        d = request()
        for s in d["streams"]:
            s["grades"]["Au"] = 0
        r = audit(d)["result"]
        self.assertIsNone(r["overall"]["components"]["Au"]["gap_pp"])
        self.assertIsNone(r["overall"]["outputs"]["reject"]["recovery_pct"]["Au"])
        self.assertIsNone(r["balanced"])
        d["streams"][2]["grades"]["Au"] = 1
        self.assertFalse(audit(d)["result"]["balanced"])

    def test_multiple_fresh_feeds_and_order(self):
        d = request()
        fresh = d["streams"][0]
        fresh["mass"] = 40
        fresh["grades"]["Cu"] = 1.5
        d["streams"].append(dict(fresh, id="second",mass=60,grades={"Cu":1.25,"Au":3}))
        d["streams"].reverse()
        d["stages"].reverse()
        r = audit(d)["result"]
        self.assertTrue(r["balanced"])
        self.assertAlmostEqual(r["overall"]["outputs"]["final_conc"]["recovery_pct"]["Cu"],700/9)
        self.assertEqual(r["recycle_load_pct"],{"middling":25})

    def test_insufficient_declarations(self):
        for k in ("complete","dry_basis","steady_state"):
            with self.subTest(field=k):
                r = audit(dict(request(),**{k:False}))
                self.assertEqual(r["status"],"insufficient")
                self.assertFalse(r["result"])
                self.assertTrue(r["warnings"])

    def test_impossible_connections_and_roles(self):
        for index,updates in [(0,{"origin":"cleaner"}),(1,{"target":"typo"}),
                              (4,{"role":"transfer"}),(2,{"target":"rougher"}),
                              (4,{"role":"product"}),(1,{"role":"recycle"}),
                              (1,{"id":"FRESH"}),(0,{"target":"cleaner"})]:
            d = request()
            d["streams"][index].update(updates)
            with self.subTest(index=index,updates=updates), self.assertRaises(ValueError):
                audit(d)

    def test_data_guards(self):
        for k,v in [("mass_unit","L/h"),("grade_units",{"Cu":"kg/t","Au":"g/t"}),
                    ("stages",["rougher","cleaner","ghost"]),("tolerance_pp",-1)]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                audit(dict(request(),**{k:v}))
        for change in ({"mass":-5},{"mass":True},{"mass":math.inf},{"mass":"5"},
                       {"source":" "},{"grades":{"Cu":3}},{"grades":{"Cu":110,"Au":1}},
                       {"grades":{"Cu":1,"Ag":1}},{"run":"different"}):
            d = request()
            d["streams"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit(d)


class SolverTests(unittest.TestCase):
    def test_reconstruct_measured_example(self):
        result = solve(request("flow_solve"))
        r = result["result"]
        self.assertTrue(r["balanced"])
        self.assertEqual(r["basis"],"model")
        self.assertFalse(result["training_allowed"])
        indexed = {s["id"]:s for s in r["solved_streams"]}
        for row in request()["streams"]:
            output = indexed[row["id"]]
            self.assertAlmostEqual(output["mass"],row["mass"],places=9)
            for k,v in row["grades"].items():
                self.assertAlmostEqual(output["grades"][k],v,places=9)
        self.assertAlmostEqual(r["overall"]["outputs"]["final_conc"]["recovery_pct"]["Au"],50)

    def test_unbalanced_splits_rejected(self):
        for field in ("mass","Cu"):
            d = request("flow_solve")
            if field == "mass":
                d["routes"][0]["mass_pct"] = 39
            else:
                d["routes"][0]["distribution_pct"]["Cu"] = 85
            with self.subTest(field=field), self.assertRaises(ValueError):
                solve(d)

    def test_component_trapped_in_closed_loop(self):
        d = request("flow_solve")
        for s,v in zip(d["routes"], [100,0,0,100]):
            s["distribution_pct"]["Au"] = v
        r = solve(d)
        self.assertEqual(r["status"],"insufficient")
        self.assertFalse(r["result"])
        self.assertTrue(any("Au" in w for w in r["warnings"]))

    def test_no_unphysical_grade(self):
        d = request("flow_solve")
        d["feeds"][0]["grades"]["Cu"] = 85
        r = solve(d)
        self.assertEqual(r["status"],"insufficient")
        self.assertFalse(r["result"])

    def test_no_unknown_feed_or_missing_run_condition(self):
        d = request("flow_solve")
        d["feeds"][0]["grades"]["Au"] = None
        self.assertEqual(solve(d)["status"],"insufficient")
        self.assertFalse(solve(dict(request("flow_solve"),steady_state=False))["result"])


class EvidenceTests(unittest.TestCase):
    def test_compare_demo(self):
        r = pdf(request("flow_verify_pdf"))
        self.assertEqual(r["provenance.json"]["pdf"]["sha256"], request("flow_verify_pdf")["sha256"])
        c = r["result"]["comparison"]["C"]
        self.assertEqual(c["reported_recovery_pct"],80)
        self.assertAlmostEqual(c["recovery_difference_pp"],0)
        self.assertEqual(c["reported_basis"],"unspecified")
        self.assertTrue(any("口径" in w for w in r["warnings"]))
        self.assertFalse(r["training_allowed"])

    def test_wrong_evidence_not_accepted(self):
        for k,v in [("file","../OreRead-demo.pdf"),("sha256","0"*64),("conditions",{"Test":"B"}),
                    ("analyte","Cu"),("stage","bogus")]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                pdf(dict(request("flow_verify_pdf"),**{k:v}))
        for change in ({"stream":"ore"},{"record":"stale"},{"product":"Tailings"},{"stream":"T"}):
            d = request("flow_verify_pdf")
            d["links"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                pdf(d)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def session(self, modules, expected):
        exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
        args = ["--modules",modules]
        if "read" in modules:
            args += ["--root",str(ROOT)]
        async with stdio_client(StdioServerParameters(command=str(exe),args=args)) as (r,w):
            async with ClientSession(r,w) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                names = {t.name for t in tools}
                self.assertEqual(len(names),expected)
                self.assertEqual("flow_verify_pdf" in names,"read" in modules and "calc" in modules)
                for t in tools:
                    self.assertTrue(t.annotations.readOnlyHint)
                    self.assertFalse(t.annotations.openWorldHint)
                for name in sorted(names & {"flow_balance","flow_solve","flow_verify_pdf"}):
                    response = await client.call_tool(name,{"data":request(name)})
                    self.assertFalse(response.isError,str(response.content)[:200])
                    self.assertFalse(response.structuredContent["training_allowed"])
                    self.assertTrue(response.structuredContent["review_required"])
                bad = await client.call_tool("flow_balance",{"data":dict(request(),mass_unit="g/t")})
                self.assertTrue(bad.isError)

    async def test_flow_only(self):
        await self.session("flow",2)

    async def test_no_pdf_bridge_without_calc(self):
        await self.session("read,flow",11)

    async def test_all(self):
        await self.session("read,calc,vision,electro,knowledge,bench,flow",32)
