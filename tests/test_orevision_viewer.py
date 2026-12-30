"""Local export and raster quality checks; no remote calls."""
import csv
import json
import unittest
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw
from samples import fixtures, examples
from orevision.core import evaluate


class AppTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        fixtures(self.root)

    def test_new_folder_and_csv(self):
        from orevision.viewer import export_result
        for tool, case in examples().items():
            folder = self.root/tool
            record = evaluate(tool,case,self.root)
            export_result(folder,record)
            with self.assertRaises(FileExistsError):
                export_result(folder,record)
            with (folder/"readings.csv").open(encoding="utf-8-sig",newline="") as h:
                self.assertTrue(list(csv.DictReader(h)))
            for file in ("provenance.json","confidence.json"):
                self.assertEqual(record[file],json.loads((folder/file).read_text("utf8")))
            self.assertFalse(json.loads((folder/"result.json").read_text("utf8"))["training_allowed"])

    def test_opaque_jpeg(self):
        with Image.open(self.root/"curve.png") as im:
            im.save(self.root/"chart.jpg",quality=95,subsampling=0)
        x = dict(examples()["digitize_curve"],file="chart.jpg",tolerance=40)
        r = evaluate("digitize_curve",x,self.root)
        self.assertGreaterEqual(r["result"]["valid"],18)

    def test_hidden_color(self):
        im=Image.new("RGBA",(241,141),(18,104,188,0))
        im.save(self.root/"hidden.png")
        x=dict(examples()["digitize_curve"],file="hidden.png")
        self.assertEqual(evaluate("digitize_curve",x,self.root)["status"],"insufficient")

    def test_dont_use_clockwise_exif(self):
        ex=Image.Exif()
        ex[274]=6
        Image.new("RGB",(241,141),"white").save(self.root/"oriented.jpg",exif=ex)
        x=dict(examples()["digitize_curve"],file="oriented.jpg")
        with self.assertRaises(ValueError):
            evaluate("digitize_curve",x,self.root)

    def test_corrupt_image(self):
        (self.root/"broken.png").write_bytes(b"broken")
        x=dict(examples()["digitize_curve"],file="broken.png")
        with self.assertRaises(ValueError):
            evaluate("digitize_curve",x,self.root)

    def test_no_reference_warning(self):
        x=dict(examples()["calibrated_points"],x=dict(start=-1,end=1,unit="V"))
        self.assertIn("参比",str(evaluate("calibrated_points",x,self.root)["warnings"]))

    def test_plateau_and_ambiguous_cases(self):
        image=Image.new("RGB",(241,141),"white")
        d=ImageDraw.Draw(image)
        d.line([(20,110),(80,35),(100,35),(120,110),(220,110)],fill="#1268bc")
        image.save(self.root/"plateau.png")
        x=dict(examples()["xrd_peaks"],file="plateau.png")
        peaks=evaluate("xrd_peaks",x,self.root)["result"]["peaks"]
        self.assertEqual(len(peaks),1)
        self.assertAlmostEqual(peaks[0]["x"],38,delta=1)
        self.assertLessEqual(peaks[0]["x_interval"][0],34)
        self.assertGreaterEqual(peaks[0]["x_interval"][1],42)
