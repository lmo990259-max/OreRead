import copy
import json
from pathlib import Path
import tempfile
import unittest
from samples import fixtures, examples, sample


class Vision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        fixtures(cls.base)
        cls.addClassCleanup(cls.tmp.cleanup)

    def setUp(self):
        self.c = examples()

    def run_tool(self, name="digitize_curve", **edits):
        from orevision.core import evaluate
        return evaluate(name, dict(self.c[name], **edits), self.base)

    def test_curve_and_units(self):
        pts = self.run_tool()["result"]["points"]
        self.assertEqual(len(pts), 21)
        for p in pts:
            if p["y"] is not None:
                self.assertAlmostEqual(p["y"], 10+8*p["x"], delta=1.5)
        self.assertGreaterEqual(sum(p["y"] is not None for p in pts), 19)

    def test_keep_gaps(self):
        r = self.run_tool(file="gap.png")
        self.assertIsNone(r["result"]["points"][10]["y"])
        self.assertIn("missing", r["extraction_log.md"])

    def test_ambiguous_same_color(self):
        p = self.run_tool(file="twin.png")["result"]["points"][10]
        self.assertEqual(p["quality"], "ambiguous")
        self.assertIsNone(p["y"])

    def test_no_invented_signal(self):
        r = self.run_tool(file="empty.png")
        self.assertEqual(r["status"], "insufficient")
        self.assertEqual(r["result"]["valid"], 0)

    def test_reversed_log_axis(self):
        r = self.run_tool("calibrated_points", x=dict(start=100,end=1,unit="Hz",log=True))
        self.assertAlmostEqual(r["result"]["points"][1]["x"], 10)
        self.assertEqual(len(r["result"]["points"]), 4)

    def test_log_intervals(self):
        p = self.run_tool("calibrated_points", y=dict(start=1,end=100,unit="A",log=True))["result"]["points"][1]
        self.assertAlmostEqual(p["y"], 10)
        self.assertLess(p["y_interval"][0],10)
        self.assertGreater(p["y_interval"][1],10)

    def test_missing_and_invalid_axes(self):
        for change in [dict(x={"start":0,"end":20,"log":True,"unit":"Hz"}),dict(right=20),
                       dict(top=-1),dict(bottom=146),dict(color="#ffffff"),dict(samples=99999),
                       dict(left=True),dict(y={"start":0,"end":0,"unit":"%"})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_tool(**change)

    def test_no_extrapolation(self):
        with self.assertRaises(ValueError):
            self.run_tool("calibrated_points",points=[[0,0]])

    def test_nyquist_sign(self):
        p = self.run_tool("nyquist_trace")["result"]["points"][10]
        self.assertAlmostEqual(p["im"],-9,delta=.2)
        self.assertEqual(p["re"],10)
        self.assertIsNone(p["frequency_Hz"])

    def test_nyquist_positive_im(self):
        p = self.run_tool("nyquist_trace",ordinate="Im")["result"]["points"][10]
        self.assertAlmostEqual(p["im"],9,delta=.2)

    def test_no_mixed_impedance_units(self):
        with self.assertRaises(ValueError):
            self.run_tool("nyquist_trace", x=dict(start=0,end=1,unit="kohm"))

    def test_xrd_peak_positions(self):
        r = self.run_tool("xrd_peaks")["result"]["peaks"]
        self.assertEqual(len(r),2)
        for p, val in zip(r,[30,70]):
            self.assertAlmostEqual(p["x"],val,delta=.81)

    def test_no_false_peak(self):
        self.assertFalse(self.run_tool("xrd_peaks", file="empty.png")["result"]["peaks"])

    def test_incorrect_xrd_units(self):
        with self.assertRaises(ValueError):
            self.run_tool("xrd_peaks", x=dict(start=0,end=30,unit="Hz"))

    def test_sem_length(self):
        p = self.run_tool("sem_lengths")["result"]["segments"][0]
        self.assertEqual(p["length"],5)
        self.assertLess(p["interval"][0], 5)
        self.assertGreater(p["interval"][1], 5)

    def test_scale_guard(self):
        for patch in [dict(scale=[[0,0],[0,0]]),dict(length=0),dict(unit="Hz"),
                      dict(segments=[[[99,1],[241,1]]])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.run_tool("sem_lengths",**patch)

    def test_sandbox(self):
        for f in ["../curve.png",str(self.base/"curve.png"),"https://bad.invalid/a.png","fake.txt","bad.png"]:
            with self.subTest(f=f), self.assertRaises(ValueError):
                self.run_tool(file=f)

    def test_records(self):
        for name in self.c:
            r = self.run_tool(name)
            self.assertFalse(r["training_allowed"])
            self.assertTrue(r["review_required"])
            self.assertEqual(len(r["provenance.json"]["sha256"]),64)
            self.assertTrue(r["confidence.json"])
            self.assertTrue(r["extraction_log.md"])
            self.assertNotIn(str(self.base),json.dumps(r))
            json.dumps(r,allow_nan=False)
