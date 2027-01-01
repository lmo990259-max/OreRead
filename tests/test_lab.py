"""Numerical, identity and transport checks for the OreLab MCP module."""
import json
import math
import os
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
DESIGN, RANGE, ANOVA, COMPARE = "lab_design", "lab_range", "lab_anova", "lab_compare"


def request(name):
    return json.loads((ROOT/"examples/lab.json").read_text("utf8"))[name]["data"]


def call(name, data=None):
    from oremind.lab import calculate
    return calculate(name, request(name) if data is None else data)


def plan(code, n, size):
    return dict(request(DESIGN),design=code,
                factors=[dict(name=f"x{i}",unit="g/t",levels=list(range(size))) for i in range(n)])


class DesignTests(unittest.TestCase):
    def test_pairwise_balance(self):
        for code,n,size,count in [("L4",3,2,4),("L8",7,2,8),("L9",4,3,9)]:
            for width in range(3 if code=="L8" else 2,n+1):
                with self.subTest(code=code,width=width):
                    r = call(DESIGN,plan(code,width,size))["result"]["runs"]
                    self.assertEqual(len(r),count)
                    self.assertEqual(len({tuple(x["settings"].values()) for x in r}),count)
                    for j,k in combinations(range(width),2):
                        counts = Counter((x["settings"][f"x{j}"], x["settings"][f"x{k}"]) for x in r)
                        self.assertEqual(len(counts),size*size)
                        self.assertEqual(set(counts.values()),{count//(size*size)})

    def test_seed_changes_only_order(self):
        a = call(DESIGN)["result"]["runs"]
        b = call(DESIGN,dict(request(DESIGN),seed=112))["result"]["runs"]
        self.assertEqual(a,call(DESIGN)["result"]["runs"])
        self.assertNotEqual([x["id"] for x in a],[x["id"] for x in b])
        self.assertEqual({x["id"]:x["settings"] for x in a},{x["id"]:x["settings"] for x in b})

    def test_explicit_replicates(self):
        plan1 = request(ANOVA)["plan"]
        r = call(DESIGN,plan1)["result"]["runs"]
        self.assertEqual(len(set(x["id"] for x in r)),9)
        self.assertEqual(Counter(x["settings"]["PAX"] for x in r),{10:3,20:3,30:3})

    def test_invalid_array_shapes(self):
        for args in [("L9",2,2),("L4",4,2),("L8",2,2),("one_factor",2,3)]:
            with self.subTest(args=args),self.assertRaises(ValueError):
                call(DESIGN,plan(*args))

    def test_guard_factor_labels_and_values(self):
        for levels in ([1,1.0,2],[1,"2",3],[1,True,3],[0,math.inf,3],[" A","a","B"]):
            d = request(DESIGN)
            d["factors"][0]["levels"] = levels
            with self.subTest(levels=levels),self.assertRaises(ValueError):
                call(DESIGN,d)
        d = request(DESIGN)
        d["factors"][1]["name"]=" pax "
        with self.assertRaises(ValueError):
            call(DESIGN,d)

    def test_categorical_design(self):
        d = plan("L4",3,2)
        d["factors"][0]["levels"]=["ore A","ore B"]
        r = call(DESIGN,d)["result"]["runs"]
        self.assertEqual({x["settings"]["x0"] for x in r},{"ore A","ore B"})


class StatisticsTests(unittest.TestCase):
    def test_l9_level_totals_and_ties(self):
        result = call(RANGE)
        factors = result["result"]["factors"]
        self.assertAlmostEqual(factors["PAX"]["range"],5)
        self.assertEqual(factors["PAX"]["preferred_levels"],[20])
        self.assertEqual(factors["PAX"]["levels"][0]["sum"],225)
        self.assertEqual(factors["PAX"]["levels"][0]["mean"],75)
        self.assertEqual(factors["MIBC"]["preferred_levels"],[5,10,15])
        self.assertEqual(result["result"]["order"][0],["PAX"])
        self.assertEqual(set(result["result"]["order"][1]),{"pH","Time"})
        self.assertTrue(result["warnings"])

    def test_reverse_goal(self):
        d = request(RANGE)
        d["response"]["direction"] = "min"
        self.assertEqual(call(RANGE,d)["result"]["factors"]["PAX"]["preferred_levels"],[10])

    def test_one_way_known_values(self):
        d = request(ANOVA)
        r = call(ANOVA,d)["result"]
        self.assertEqual(r["n_runs"],9)
        self.assertAlmostEqual(r["total_ss"],192)
        self.assertAlmostEqual(r["pure_error"]["ss"],24)
        self.assertEqual(r["pure_error"]["df"],6)
        f = r["factors"]["PAX"]
        self.assertEqual(f["df"],2)
        self.assertAlmostEqual(f["ss"],168)
        self.assertAlmostEqual(f["f"],21)
        self.assertAlmostEqual(f["p_raw"],1/512,places=13)
        self.assertEqual(r["lack_of_fit"]["df"],0)
        d["runs"].reverse()
        self.assertEqual(call(ANOVA,d)["result"],r)

    def test_technical_readings_do_not_inflate_n(self):
        d = request(ANOVA)
        d["runs"][0]["metrics"]["Cu recovery"]["readings"]=[69,72,75]
        self.assertEqual(call(ANOVA,d)["result"],call(ANOVA)["result"])

    def test_saturated_unreplicated_design(self):
        d = dict(request(RANGE),independent=True)
        for width in (4,3):
            item = json.loads(json.dumps(d))
            if width == 3:
                item["plan"]["factors"].pop()
                for row in item["runs"]:
                    row["settings"].pop("MIBC")
                    row["factor_units"].pop("MIBC")
            r = call(ANOVA,item)
            self.assertEqual(r["status"],"insufficient")
            self.assertEqual(r["result"]["pure_error"]["df"],0)
            self.assertIsNone(r["result"]["factors"]["PAX"]["p_raw"])
            self.assertIsNone(r["result"]["factors"]["PAX"]["f"])

    def test_no_test_without_independence(self):
        r = call(ANOVA,dict(request(ANOVA),independent=False))
        self.assertEqual(r["status"],"insufficient")
        self.assertIsNone(r["result"]["factors"]["PAX"]["p_raw"])

    def test_zero_variance_guard(self):
        d = request(ANOVA)
        for i,row in enumerate(d["runs"]):
            row["metrics"]["Cu recovery"]["readings"]=[70+i//3]
        r = call(ANOVA,d)
        self.assertIsNone(r["result"]["factors"]["PAX"]["f"])
        self.assertEqual(r["status"],"insufficient")
        json.dumps(r,allow_nan=False)

    def test_refuse_incomplete_or_wrong_mapping(self):
        d = request(ANOVA)
        d["runs"].pop()
        self.assertEqual(call(ANOVA,d)["status"],"insufficient")
        for edit in [dict(id="T01-R02"),dict(id="Z99"),dict(settings={"PAX":20}),
                     dict(unit_id="Synthetic dose B-1-2"),dict(source="")]:
            d = request(ANOVA)
            d["runs"][0].update(edit)
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                call(ANOVA,d)

    def test_units_and_percentages(self):
        for change in [dict(unit="g/t"),dict(readings=[100.01]),dict(readings=["70"]),
                       dict(readings=[False]),dict(readings=[math.nan])]:
            d = request(ANOVA)
            d["runs"][0]["metrics"]["Cu recovery"].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                call(ANOVA,d)

    def test_no_observation_imputation(self):
        for name in [RANGE, ANOVA, COMPARE]:
            d = request(name)
            d["runs"][1]["metrics"]["Cu recovery"]["readings"] = [None]
            out = call(name,d)
            self.assertEqual(out["status"],"insufficient")
            self.assertFalse(out["result"])
            self.assertTrue(any(d["runs"][1]["id"] in w for w in out["warnings"]))

    def test_pareto_with_threshold(self):
        r = call(COMPARE)["result"]
        self.assertEqual(r["pareto"],["T01","T02"])
        self.assertFalse(r["treatments"]["T03"]["eligible"])
        self.assertEqual(r["treatments"]["T02"]["means"]["Cu recovery"],82)
        self.assertEqual(r["treatments"]["T02"]["means"]["Cu grade"],21)
        self.assertEqual(len(r["treatments"]["T01"]["run_ids"]),3)

    def test_pareto_min_and_max(self):
        d = request(COMPARE)
        d["criteria"][1]["direction"] = "min"
        del d["criteria"][1]["minimum"]
        r = call(COMPARE,d)["result"]
        self.assertEqual(r["pareto"],["T03"])
        self.assertIn("T03",r["treatments"]["T02"]["dominated_by"])

    def test_no_eligible_setting(self):
        d = request(COMPARE)
        d["criteria"][1]["minimum"] = 25
        r = call(COMPARE,d)
        self.assertEqual(r["result"]["pareto"],[])
        self.assertTrue(r["warnings"])


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def check(self,modules,n):
        exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
        args = ["--modules",modules]
        if "read" in modules:
            args.extend(["--root",str(ROOT/"examples")])
        async with stdio_client(StdioServerParameters(command=str(exe),args=args)) as (r,w):
            async with ClientSession(r,w) as c:
                await c.initialize()
                tools = (await c.list_tools()).tools
                self.assertEqual(len(tools),n)
                self.assertTrue(all(t.annotations.readOnlyHint and not t.annotations.openWorldHint for t in tools))
                for name in [DESIGN,RANGE,ANOVA,COMPARE]:
                    out = await c.call_tool(name,{"data":request(name)})
                    self.assertFalse(out.isError,str(out.content)[:250])
                    self.assertFalse(out.structuredContent["training_allowed"])
                    self.assertTrue(out.structuredContent["review_required"])
                    self.assertEqual(out.structuredContent["status"],"review")
                bad = await c.call_tool(DESIGN,{"data":dict(request(DESIGN),replicates=0)})
                self.assertTrue(bad.isError)

    async def test_lab_only(self):
        await self.check("lab",4)

    async def test_every_module(self):
        await self.check("read,calc,vision,electro,flow,knowledge,bench,lab",36)
