"""Electrochemical MCP contracts. All curves are synthetic."""
import json
import math
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1] / "examples"
SWEEP = "electro_sweep"
CHARGE = "electro_charge"
EIS = "electro_nyquist"
IMAGE = "electro_review_points"


def cases():
    return json.loads((ROOT / "electro.json").read_text(encoding="utf8"))


def run(name, **update):
    from oremind.electro import calculate
    return calculate(name, dict(cases()[name]["data"], **update))


def image(**update):
    from oremind.electro import review_image
    return review_image(ROOT / "vision", dict(cases()[IMAGE]["data"], **update))


class SweepTests(unittest.TestCase):
    def test_retain_order_and_reference(self):
        d = run(SWEEP)
        self.assertTrue(d["review_required"])
        self.assertFalse(d["training_allowed"])
        self.assertEqual(d["provenance.json"]["input"], cases()[SWEEP]["data"])
        a, b = d["result"]["branches"]
        self.assertEqual((a["direction"], b["direction"]), ("increasing", "decreasing"))
        self.assertEqual((a["end_index"], b["start_index"]), (5, 5))
        self.assertEqual(a["extrema"][0]["index"], 3)
        self.assertEqual(b["extrema"][0]["index"], 8)
        self.assertEqual(b["extrema"][0]["current"], -3)
        self.assertAlmostEqual(b["extrema"][0]["potential_V"], -.2)
        self.assertEqual(d["result"]["reference"], "Ag/AgCl, 3 M KCl")

    def test_decreasing_first(self):
        values = cases()[SWEEP]["data"]["points"]
        r = run(SWEEP, points=[[-x, -y] for x, y in values])["result"]
        self.assertEqual(r["branches"][0]["direction"], "decreasing")
        self.assertEqual(r["branches"][0]["extrema"][0]["type"], "minimum")

    def test_lsv_no_peak_at_endpoint_or_plateau(self):
        r = run(SWEEP, mode="LSV", points=[[3,1],[2,3],[1,3],[0,2]])
        self.assertEqual(r["result"]["branches"][0]["extrema"], [])
        self.assertTrue(r["warnings"])

    def test_do_not_sort_bridge_or_invent_reference(self):
        for patch in [dict(mode="LSV"), dict(reference=None), dict(continuous=False),
                      dict(points=[[0,1],[1,2],[1,3],[0,0],[-1,0]]),
                      dict(points=[[0,0],[1,1],[2,1],[3,1],[4,0]]),
                      dict(points=[[0,1],[1,3],[2,1],[1,0],[0,0],[1,1],[2,2]])]:
            with self.subTest(patch=patch):
                result = run(SWEEP, **patch)
                self.assertEqual(result["status"], "insufficient")
                self.assertFalse(result["result"])
                self.assertTrue(result["warnings"])


class ChargeTests(unittest.TestCase):
    def test_irregular_sign_crossing(self):
        r = run(CHARGE)["result"]
        self.assertAlmostEqual(r["charge_C"]["negative"], -.007)
        self.assertAlmostEqual(r["charge_C"]["positive"], .004)
        self.assertAlmostEqual(r["charge_C"]["net"], -.003)
        self.assertEqual(r["duration_s"], 5)
        self.assertEqual(r["zero_crossings_s"], [3.0])

    def test_time_offset_reversed_current_and_minutes(self):
        r = run(CHARGE, x_unit="min", max_gap_s=120, y_unit="A",
                points=[[10,3],[11,-1],[13,-1]])["result"]
        self.assertAlmostEqual(r["charge_C"]["positive"], 67.5)
        self.assertAlmostEqual(r["charge_C"]["negative"], -127.5)
        self.assertAlmostEqual(r["charge_C"]["net"], -60)
        self.assertEqual(r["zero_crossings_s"], [645.0])

    def test_density_requires_area_for_total(self):
        k = dict(y_unit="mA/cm2", points=[[0,0],[1,1],[2,0]])
        d = run(CHARGE, **k)["result"]
        self.assertIsNone(d["charge_C"])
        self.assertAlmostEqual(d["charge_C_cm2"]["net"], .001)
        r = run(CHARGE, area={"cm2":2,"source":"synthetic exposed area"}, **k)
        self.assertAlmostEqual(r["result"]["charge_C"]["net"], .002)
        with self.assertRaises(ValueError):
            run(CHARGE, area={"cm2":2,"source":"synthetic exposed area"})

    def test_missing_or_unordered(self):
        for patch in [dict(max_gap_s=2.9), dict(continuous=False),
                      dict(points=[[1,0],[1,-4]]), dict(points=[[2,-1],[1,4]])]:
            with self.subTest(patch=patch):
                d = run(CHARGE, **patch)
                self.assertEqual(d["status"], "insufficient")
                self.assertFalse(d["result"])

    def test_microamps_and_milliseconds(self):
        r = run(CHARGE, x_unit="ms", y_unit="µA", points=[[2,-2],[5,-2]])["result"]
        self.assertAlmostEqual(r["charge_C"]["net"], -6e-9, places=15)

    def test_no_implied_coverage_from_zero_current(self):
        d = run(CHARGE, points=[[5,0],[7,0]])["result"]
        self.assertEqual(d["duration_s"],2)
        self.assertEqual(d["charge_C"]["net"],0)

    def test_malformed_and_nonfinite(self):
        for bad in [dict(x_unit="V"), dict(y_unit="g/t"), dict(source=" "),
                    dict(points=[[0,1],[1,None]]), dict(points=[[0,True],[1,1]]),
                    dict(points=[[0,1],[1,math.nan]]), dict(max_gap_s=0),
                    dict(max_gap_s="3"), dict(points=[[0,1]]*2001), dict(private="x")]:
            with self.subTest(patch=list(bad)), self.assertRaises(ValueError):
                run(CHARGE, **bad)


class ImpedanceTests(unittest.TestCase):
    def test_complex_quadrants(self):
        r = run(EIS)["result"]["points"][1]
        self.assertEqual((r["im"],r["magnitude"],r["frequency_Hz"]),(-4,5,100))
        self.assertAlmostEqual(r["phase_deg"], -53.130102354)
        r = run(EIS, ordinate="Im", points=[[-3,4],[0,0]], frequency_Hz=None)["result"]["points"]
        self.assertAlmostEqual(r[0]["phase_deg"],126.869897646)
        self.assertIsNone(r[1]["phase_deg"])
        self.assertIsNone(r[0]["frequency_Hz"])

    def test_frequency_pairing_and_units(self):
        for bad in [dict(frequency_Hz=[10,1]),dict(frequency_Hz=[1,3,2]),
                    dict(frequency_Hz=[1,1,1]), dict(frequency_Hz=[2,1,0]),
                    dict(y_unit="Ω·cm²"),dict(ordinate="imag?")]:
            with self.subTest(patch=bad), self.assertRaises(ValueError):
                run(EIS, **bad)


class ImageTests(unittest.TestCase):
    def test_re_read_and_calibration(self):
        d = image()
        meta = d["provenance.json"]["vision"]
        self.assertEqual(meta["sha256"],cases()[IMAGE]["data"]["sha256"])
        self.assertEqual(meta["points"][2]["px"],120)
        self.assertIn("x_interval",meta["points"][2])
        peak = d["result"]["points"][2]
        self.assertAlmostEqual(peak["re"],10)
        self.assertAlmostEqual(peak["im"],-9)
        self.assertIsNone(peak["frequency_Hz"])
        self.assertFalse(d["training_allowed"])

    def test_missing_sha_outside_stale_wrong_axes(self):
        f = cases()[IMAGE]["data"]["frame"]
        for bad in [dict(sha256=None),dict(sha256="0"*64),dict(frame=dict(f,file="../eis.png")),
                    dict(frame=dict(f, points=[[0,0],[80,39]])),
                    dict(analysis={"kind":"time","continuous":True,"max_gap_s":5})]:
            with self.subTest(patch=list(bad)), self.assertRaises(ValueError):
                image(**bad)


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def check_tools(self, modules, count):
        exe = Path(sys.executable).with_name("oremind-mcp.exe" if os.name=="nt" else "oremind-mcp")
        with tempfile.TemporaryDirectory() as tmp:
            flags = ["--modules",modules]
            if "vision" in modules:
                shutil.copyfile(ROOT/"vision/eis.png", Path(tmp)/"eis.png")
                flags += ["--root", tmp, "--image-root", tmp]
            before = {p.name:p.read_bytes() for p in Path(tmp).iterdir()}
            async with stdio_client(StdioServerParameters(command=str(exe),args=flags)) as (r,w):
                async with ClientSession(r,w) as c:
                    await c.initialize()
                    tools = (await c.list_tools()).tools
                    self.assertEqual(len(tools),count)
                    names = {t.name for t in tools}
                    self.assertEqual(IMAGE in names, "vision" in modules)
                    for t in tools:
                        self.assertTrue(t.annotations.readOnlyHint)
                        self.assertFalse(t.annotations.openWorldHint)
                    for name, payload in cases().items():
                        if name == IMAGE and "vision" not in modules:
                            continue
                        result = await c.call_tool(name,payload)
                        self.assertFalse(result.isError,str(result.content)[:250])
                        self.assertEqual(result.structuredContent["status"],"review")
                        self.assertFalse(result.structuredContent["training_allowed"])
                    bad = await c.call_tool(CHARGE,{"data":dict(cases()[CHARGE]["data"],y_unit="V")})
                    self.assertTrue(bad.isError)
            self.assertEqual(before,{p.name:p.read_bytes() for p in Path(tmp).iterdir()})

    async def test_only_electro(self):
        await self.check_tools("electro",3)

    async def test_all(self):
        await self.check_tools("read,calc,vision,knowledge,bench,electro",29)
