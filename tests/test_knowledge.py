"""Cross-paper safeguards. All test papers are synthetic."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from test_workbench import SAMPLE, grouped

from oremind.web import create_app


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.c = TestClient(create_app(self.base), base_url="http://127.0.0.1")
        self.c.headers.update({"X-OreMind": "local"})
        self.id = self.upload("ore.pdf", grouped())

    def upload(self, name, data):
        r = self.c.post("/api/papers", files={"file": (name, data, "application/pdf")})
        self.assertEqual(r.status_code, 200)
        return r.json()["id"]

    def ask(self, docs=None, status=200, **query):
        r = self.c.post("/api/knowledge", json={"docs": docs or [self.id], **query})
        self.assertEqual(r.status_code, status, r.text[:260])
        return r.json()

    def test_single_trace_and_aliases(self):
        for q in ("Dose 15 g/t 锌精矿回收率是多少？", "Zn concentrate recovery at Dose 15 g/t"):
            a = self.ask(question=q)
            self.assertEqual(a["total"], 1)
            hit = a["hits"][0]
            self.assertEqual(hit["source"], self.id)
            self.assertEqual(hit["values"]["element"], "Zn")
            self.assertEqual(hit["locator"]["printed_table"], "3")
            self.assertEqual(hit["locator"]["page"], 1)
            self.assertIn("Dose 15", hit["locator"]["quote"])
            self.assertIn("80.0%", a["answer"])
            self.assertIn("未注明", a["answer"])
            self.assertFalse(a["training_allowed"])
            self.assertTrue(a["review_required"])

    def test_answer_warnings_are_specific_to_the_requested_metric(self):
        for metric in ("品位", "产率"):
            result = self.ask(question="15 g/t 锌精矿" + metric)
            self.assertIn(metric, result["answer"])
            self.assertNotIn("回收率口径", result["answer"])
        self.assertIn("回收率口径未注明", self.ask(question="15 g/t 锌精矿回收率")["answer"])

    def test_multiple_never_pooled(self):
        b = self.upload("other.pdf", grouped() + b"\n")
        a = self.ask(docs=[self.id, b], question="铅精矿品位", limit=1)
        self.assertEqual(a["total"], 4)
        self.assertEqual(a["next_offset"], 1)
        self.assertIsNone(a["answer"])
        self.assertFalse(a["aggregated"])
        a = self.ask(question="铅精矿品位", offset=1)
        self.assertEqual(a["hits"][0]["values"]["condition.Condition"], "Dose 25 g/t")

    def test_grade_does_not_match_dosage(self):
        d = self.upload("au.pdf", SAMPLE)
        a = self.ask([d], question="48 g/t 金精矿回收率")
        self.assertEqual(a["total"], 0)
        self.assertIsNone(a["answer"])
        a = self.ask([d], question="A组金精矿品位")
        self.assertIn("48.00 g/t", a["answer"])

    def test_exact_condition_and_basis(self):
        for cond in ("Dose 5 g/t", "Dose 115 g/t", "Dose 15 kg/t", "Dose 15", "Dose 15 g/t + PAX"):
            a = self.ask(condition=cond, element="Zn", product="精矿")
            self.assertEqual(a["total"], 0)
        self.assertEqual(self.ask(basis="overall")["total"], 0)
        self.assertEqual(self.ask(element="Pb", condition="Dose 15g/t", product="尾矿")["total"], 1)
        self.assertEqual(self.ask(element="P")["total"], 0)

    def test_ambiguous_or_missing_restrictions(self):
        for q in ("铜和铅的精矿回收率", "锌精矿最高回收率", "给我一个最优方案", "Zn concentrate grade and recovery"):
            self.ask(question=q, status=422)
        self.ask(docs=[self.id, self.id], status=422)
        self.ask(docs=["../ore.pdf"], status=422)
        self.ask(offset=-1, status=422)

    def test_repeated_query_uses_index_but_rechecks_source(self):
        self.assertEqual(self.ask()["total"], 8)
        with patch("oreread.documents.Library.process", side_effect=AssertionError):
            self.assertEqual(self.ask(element="Zn")["total"], 4)
        (self.base / (self.id + ".pdf")).write_bytes(SAMPLE)
        self.ask(status=422)
        self.assertEqual(self.c.post("/api/papers/"+self.id+"/workbook").status_code, 422)

    def test_distinct_files_keep_records_separate(self):
        other = self.upload("new.pdf", SAMPLE)
        a = self.ask([other, self.id], element="Pb", product="Concentrate")
        self.assertEqual({h["source"] for h in a["hits"]}, {self.id})
        self.assertEqual(a["total"], 2)
        self.assertEqual(len(a["papers"]), 2)
        self.assertNotIn(str(self.base), str(a))

    def test_unsupported_table_does_not_supply_a_number(self):
        b = self.upload("missing-border.pdf", grouped(True))
        a = self.ask([b], question="Dose 15 g/t 锌精矿回收率")
        self.assertEqual(a["total"], 0)
        self.assertIsNone(a["answer"])

    def test_whole_paper_workbook(self):
        k = self.upload("=1+1.pdf", SAMPLE)
        r = self.c.post("/api/papers/"+k+"/workbook")
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r.headers["content-type"])
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(len(wb.sheetnames), 7)
        self.assertEqual(wb["复核说明"]["B2"].value, "=1+1.pdf")
        self.assertIn("1–2", wb["复核说明"]["B4"].value)
        self.assertTrue(all(c.data_type != "f" for s in wb for row in s for c in row))
        self.assertGreater(wb["产品指标"].max_row, 1)
        wb.close()
        self.assertFalse(list(self.base.glob("*.xlsx")))

    def test_short_and_natural_questions(self):
        for q in ("15 g/t 锌精矿回收率", "Dose 15 g/t 组的锌精矿的回收率是多少？"):
            r = self.ask(question=q)
            self.assertEqual(r["total"], 1)
            self.assertIn("80.0%", r["answer"])
            self.assertIn("第 1 页", r["answer"])
        self.assertEqual(self.ask(question="5 g/t 锌精矿回收率")["total"], 0)

    def test_dose_scope(self):
        from oremind.knowledge import interpret, Filters, matches
        c = interpret(Filters(question="40 g/t 铜精矿回收率"))
        def fits(name, value):
            return matches(dict(values=dict(product="Concentrate", element="Cu"),
                                conditions={name:value}), c)
        self.assertTrue(fits("Condition", "PAX 40 g/t"))
        self.assertTrue(fits("Condition", "M-2 40 g/t"))
        for name, value in (("Condition","PAX 140 g/t"), ("Grade", "40 g/t"),
                            ("Condition", "Au 40 g/t"), ("Condition", "PAX 40-60 g/t"),
                            ("Condition", "PAX 10+40 g/t"), ("Condition", "<40 g/t"),
                            ("Condition", "PAX 40 kg/t"), ("Feed", "40 g/t")):
            self.assertFalse(fits(name,value), (name, value))

    def test_element_never_matches_inside_another_symbol(self):
        self.ask(question="As concentrate recovery", status=422)
        self.ask(question="金精矿品位", element="Au", status=422)

    def test_missing_basis_and_weak_value_never_assumed(self):
        from oremind.knowledge import answer
        r = self.ask(question="Dose 15 g/t 锌精矿品位")["hits"][0]
        self.assertIn("8.0%", answer(r,"grade"))
        r["confidence"]["fields"]["grade"] = "low"
        self.assertIsNone(answer(r,"grade"))
        r["conditions"] = {}
        self.assertIsNone(answer(r,"recovery_pct"))

    def test_question_does_not_mix_two_conditions(self):
        self.assertEqual(self.ask(question="Dose 15 g/t 锌精矿总回收率")["total"],0)
        self.assertEqual(self.ask(question="Dose 15 g/t 锌精矿作业回收率")["total"],0)

    def test_chinese_order_and_units(self):
        for q in ("15g/t锌精矿的回收率是多少", "15 g/t 时，精矿中的锌回收率是多少？",
                  "请问 Dose 15 g/t 组的精矿中锌的回收率是多少？"):
            self.assertIn("80.0%", self.ask(question=q)["answer"], q)
        from oremind.knowledge import interpret, Filters, matches
        criteria = interpret(Filters(question="捕收剂 M-2 用量为 40 g/t 时，铜精矿的回收率是多少？"))
        row = dict(values=dict(product="Concentrate", element="Cu"), conditions={"Condition":"M-2 40 g/t"})
        self.assertTrue(matches(row, criteria))
        self.assertEqual(self.ask(question="Dose 25 g/t 锌精矿品位")["hits"][0]["values"]["grade"],"8.0")

    def test_partial_and_mixed_scope(self):
        for query in ("剂量 5 g/t 锌精矿回收率", "Dose 15 kg/t 精矿中的锌回收率",
                      "15 g/t pH 9 锌精矿回收率"):
            r=self.ask(question=query)
            self.assertEqual(r["total"],0,query)
        self.assertEqual(self.ask(question="Zn concentrate recovery at Dose 25 g/t")["total"], 1)
