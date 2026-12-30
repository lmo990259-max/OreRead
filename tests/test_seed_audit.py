"""Fixtures are synthetic workbooks. Never ship private labels in the tests."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from openpyxl import Workbook

from oreread.cli import main
from oreread.seed_audit import FIELDS, audit, doi, export_audit
from oreread.seed_report import render, source_link


def sample(key="R1", source="10.1234/xx", **changes):
    row = dict(zip(FIELDS, [key, "标题 "+key, source, None, "表", "Table 2", "矿物", None, "浮选",
                            "一次粗选", "精矿", "Cu", 16.7, "%", 79.4, 1.3, "原始实验",
                            "预标", None, "待复核", None]))
    row.update(changes)
    return row


class Seeds(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.d = Path(self.folder.name)
        self.f = self.d/"input_v3.xlsx"
        self.index = self.d/"cat"
        self.index.mkdir()
        self.catalog = {
            "protected":[{"doi":"10.1234/hidden","title":"A long protected test article","sha256":"a"*64}],
            "development":[{"doi":"10.1234/seen","title":"A long seen example"}]}
        for pool,rows in self.catalog.items():
            (self.index/(pool+"_sources.json")).write_text(json.dumps(rows),encoding="utf-8")

    def write(self,*rows,headers=None):
        book = Workbook()
        sheet = book.active
        sheet.title = "标注数据"
        keys = headers or [*FIELDS,"PDF SHA256"]
        sheet.append(keys)
        for row in rows:
            sheet.append([row.get(k) for k in keys])
        sheet["M2"].number_format = "0.00"
        sheet["A1002"].number_format = "0.0"
        book.create_sheet("抽样方案")["B3"] = 600
        book.create_sheet("进度统计")["B6"] = 500
        book.create_sheet("说明")["A1"] = "v2"
        book.save(self.f)
        book.close()
        return sha256(self.f.read_bytes()).hexdigest()

    def test_no_catalog_never_marks_unseen_and_keeps_precision(self):
        before = self.write(sample(品位=0.161), sample("R2",**{"产率(%)":None}))
        data = audit(self.f)
        self.assertEqual(data["stats"]["rows"],2)
        self.assertEqual(data["stats"]["pools"],{"unchecked":2})
        self.assertEqual(data["stats"]["complete"],1)
        self.assertIn("M2 底值 0.161",str(data["rows"][0]["issues"]))
        self.assertEqual(data["rows"][0]["grade"],"0.161")
        self.assertEqual(len(data["warnings"]),3)
        self.assertFalse(data["training_allowed"])
        self.assertEqual(before,sha256(self.f.read_bytes()).hexdigest())

    def test_case_doi_propagation_quarantine_precedes_development(self):
        self.write(sample("A","HTTPS://doi.org/10.1234/HIDDEN?from=web",文献="Shared title 2020"),
                   sample("B","10.1234/seen",文献="Shared title 2020",产品名称="never-output-this"),
                   sample("C","",文献="A long seen example"))
        data = audit(self.f,self.index)
        self.assertEqual(data["stats"]["pools"],{"protected":3})
        self.assertEqual(data["stats"]["sources"],1)
        self.assertNotIn("never-output-this", json.dumps(data)+render(data))
        self.assertNotIn("10.1234/hidden",render(data).lower())
        self.assertTrue(all("grade" not in x for x in data["rows"]))

    def test_exact_title_and_pdf_hash(self):
        self.write(sample("A","",文献="A long, protected TEST article"),
                   sample("B","",**{"PDF SHA256":"A"*64}),sample("C","",文献="A Long Seen Example"))
        data = audit(self.f,self.index)
        self.assertEqual(data["stats"]["pools"],{"protected":2,"development":1})

    def test_alias_requires_matching_digest_and_cannot_replace_doi(self):
        digest = self.write(sample("A","x.test/abc"),sample("B","10.1234/zz"))
        notes = {"workbook_sha256":digest,"aliases":{"x.test/abc":"10.1234/seen"}}
        data = audit(self.f,self.index,notes)
        self.assertEqual(data["stats"]["pools"],{"development":1,"unmatched":1})
        with self.assertRaises(ValueError):
            audit(self.f,self.index,dict(notes,workbook_sha256="0"*64))
        with self.assertRaises(ValueError):
            audit(self.f,self.index,dict(notes,aliases={"10.1234/zz":"10.1234/seen"}))

    def test_ambiguous_units_formula_and_ranges(self):
        self.write(sample(品位="=2+3",**{"回收率(%)":101,"产率(%)":0}),sample("R1",品位=5,品位单位="mg/L"))
        data = audit(self.f)
        self.assertEqual(data["stats"]["duplicate_ids"],1)
        self.assertEqual(data["stats"]["complete"],0)
        self.assertEqual(data["rows"][0]["mass"],"0")
        self.assertIsNone(data["rows"][0]["grade"])
        self.assertIsNone(data["rows"][0]["recovery"])
        self.assertIn("样本 ID 重复",data["rows"][0]["issues"])

    def test_snippets_and_press_are_separate(self):
        self.write(sample(备注="仅见搜索片段"),sample("R2",文献="示例 新闻稿"))
        a = audit(self.f)
        self.assertEqual(a["stats"]["evidence"],{"搜索片段":1,"新闻稿":1})

    def test_safe_html_and_immutable_output(self):
        key = self.write(sample(产品名称="<img src=x onerror=alert(1)>"))
        notes = dict(workbook_sha256=key,rows={"R1":{"status":"待查","locator":"例",
            "finding":"</script>","url":"javascript:alert(9)"}})
        html = render(audit(self.f,self.index,notes),notes)
        self.assertNotIn("<img src",html)
        self.assertNotIn("javascript:",html)
        self.assertEqual(html.count("</script>"),1)
        self.assertFalse(source_link("//example.com"))
        a = export_audit(self.f,self.d,self.index)
        b = export_audit(self.f,self.d,self.index)
        self.assertNotEqual(a,b)
        self.assertEqual(set(p.suffix for p in a.iterdir()),{".json",".html"})
        self.assertEqual(key,sha256(self.f.read_bytes()).hexdigest())

    def test_no_notes_on_protected(self):
        d = self.write(sample(source="10.1234/hidden"))
        note = {"status":"ok","locator":"x","finding":"y","url":""}
        with self.assertRaises(ValueError):
            audit(self.f,self.index,{"workbook_sha256":d,"rows":{"R1":note}})

    def test_suggestions_separate_and_validated(self):
        d = self.write(sample(**{"产率(%)":None}))
        note = {"status":"待查","locator":"表 4","finding":"抽查","url":"https://example.org","mass":"4.20"}
        notes = {"workbook_sha256":d,"rows":{"R1":note}}
        data = audit(self.f,self.index,notes)
        self.assertIsNone(data["rows"][0]["mass"])
        self.assertEqual(data["stats"]["suggested"],{"mass":1,"recovery":0})
        self.assertEqual(data["stats"]["complete"],0)
        self.assertIn("4.20%",render(data,notes))
        for changes in ({"mass":"105"},{"mass":"-2"},{"url":""},{"recovery":"50"}):
            with self.assertRaises(ValueError):
                audit(self.f,self.index,dict(notes,rows={"R1":dict(note,**changes)}))

    def test_zip_and_cli(self):
        self.write(sample(source="10.1234/seen"))
        raw = io.BytesIO()
        with ZipFile(raw,"w") as z:
            for p in self.index.glob("*.json"):
                z.write(p,"src/"+p.name)
        mid = io.BytesIO()
        with ZipFile(mid,"w") as z:
            z.writestr("folder/refactor-source.zip",raw.getvalue())
        fn = self.d/"bundle.zip"
        with ZipFile(fn,"w") as z:
            z.writestr("离线版与独立首测.zip",mid.getvalue())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["audit-seeds",str(self.f),"--catalog",str(fn),"-o",str(self.d)]),0)
        report,=self.d.glob("seeds-*/seed-audit.json")
        data=json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["stats"]["pools"],{"development":1})
        self.assertFalse((self.d/"src").exists())
        self.assertNotEqual(data["schema"],"oreread.gold/1")

    def test_bad_headers_and_bad_archive(self):
        self.write(sample(),headers=FIELDS[:-1])
        with self.assertRaises(ValueError):
            audit(self.f)
        self.f.write_bytes(b"invalid")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["audit-seeds",str(self.f)]),1)

    def test_doi_formats(self):
        self.assertEqual(doi("https://doi.org/10.1101/M.12#title"),"10.1101/m.12")
        self.assertEqual(doi("(10.1101/ABC(04))."),"10.1101/abc(04)")
        self.assertIsNone(doi("example.org/something"))
