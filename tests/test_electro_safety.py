"""Additional refusal and consistency tests using synthetic points."""
import copy
import random
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from test_electro import CHARGE, SWEEP, run


class TraceSafety(unittest.TestCase):
    def test_unknown_reference_markers(self):
        for reference in ["unknown", "N/A", "未注明", "?", "未知"]:
            with self.subTest(reference=reference):
                self.assertEqual(run(SWEEP, reference=reference)["status"], "insufficient")

    def test_density_label(self):
        d = run(SWEEP, y_unit="mA/cm²")["result"]["branches"][0]["extrema"][0]
        self.assertNotIn("current",d)
        self.assertEqual(d["current_density"],4)

    def test_time_gate_uses_printed_decimals(self):
        d = run(CHARGE,max_gap_s=.1, points=[[.2,1],[.3,0],[.4,0]])
        self.assertEqual(d["status"],"review")
        d = run(CHARGE,max_gap_s=.1, points=[[.2,1],[.30000000000001,0]])
        self.assertEqual(d["status"],"insufficient")

    def test_signed_charge_invariant(self):
        # A fixed seed and an independent check using the integral of |I|.
        gen = random.Random(671)
        for _ in range(64):
            p = [[0, gen.randint(-50,50)]]
            for i in range(16):
                p.append([p[-1][0]+gen.randint(1,8),gen.randint(-50,50)])
            a = run(CHARGE,max_gap_s=8,points=p)["result"]["charge_C"]
            signed = absolute = 0
            for (x,y),(t,v) in zip(p,p[1:]):
                signed += (t-x)*(v+y)/2000
                if y*v < 0:
                    absolute += (t-x)*(v*v+y*y)/(abs(v-y)*2000)
                else:
                    absolute += (t-x)*abs(v+y)/2000
            self.assertAlmostEqual(a["net"],signed,places=12)
            self.assertAlmostEqual(a["positive"]-a["negative"],absolute,places=12)
            self.assertAlmostEqual(a["positive"]+a["negative"],a["net"],places=12)


class SyntheticCalibration(unittest.TestCase):
    def review(self, points, x, y, spec, reference=None):
        from orevision.core import evaluate
        from oremind.electro import review_image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            im = Image.new("RGB", (121,121), "white")
            for p in points:
                im.putpixel(tuple(p),(12,80,96))
            im.save(root/"s.png")
            frame = dict(file="s.png",source="synthetic clicks",left=10,right=110,
                         bottom=110,top=10,x=x,y=y,reference=reference,points=points)
            original = evaluate("calibrated_points",frame,root)
            req = dict(frame=frame,sha256=original["provenance.json"]["sha256"],analysis=spec)
            saved = copy.deepcopy(req)
            d = review_image(root,req)
            self.assertEqual(req,saved)
            self.assertEqual(d["provenance.json"]["vision"]["points"],original["result"]["points"])
            return d

    def test_reverse_scan_preserved(self):
        d = self.review([[10,60],[60,20],[110,60],[60,100],[10,60]],
                        dict(start=-.5,end=.5,unit="V"),dict(start=-5,end=5,unit="mA"),
                        dict(kind="sweep",mode="CV",continuous=True),"SCE")
        b = d["result"]["branches"]
        self.assertEqual([p["extrema"][0]["current"] for p in b],[4,-4])
        self.assertEqual(d["result"]["reference"],"SCE")

    def test_irregular_time_from_pixels(self):
        d = self.review([[10,100],[50,80],[110,20]],
                        dict(start=0,end=5,unit="s"),dict(start=-5,end=5,unit="mA"),
                        dict(kind="time",continuous=True,max_gap_s=3))
        self.assertAlmostEqual(d["result"]["charge_C"]["net"],-.003)

    def test_uncalibrated_reference(self):
        d = self.review([[10,90],[60,20],[110,50]],dict(start=-.5,end=.5,unit="V"),
                        dict(start=-5,end=5,unit="mA"),dict(kind="sweep",mode="LSV",continuous=True))
        self.assertEqual(d["status"],"insufficient")
