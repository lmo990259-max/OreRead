"""Regression checks for a narrow answer in an incompletely readable search scope."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from oreread.documents import Library
from oremind.knowledge import Filters, lookup, scan
from test_dose_columns import grid_pdf, BODY
from test_continuation import continued
from test_chinese_groups import make_page


class CoverageTests(TestCase):
    def test_failed_page_cannot_make_a_unique_answer(self):
        original = Library.process
        def fail_one(page, entry, mode, **kw):
            if page.page_number == 2:
                raise ValueError("unreadable part")
            return original(page, entry, mode, **kw)
        with patch.object(Library, "process", side_effect=fail_one):
            index = scan(continued())
        data = lookup([("two.pdf", index)],Filters(question="PAX 12 g/t 铜精矿回收率"))
        self.assertEqual(data["total"],1)
        self.assertIsNone(data["answer"])
        self.assertIsNone(data["answer_id"])
        self.assertTrue(data["coverage_limited"])
        self.assertEqual(data["papers"][0]["unread_pages"],[2])
        self.assertFalse(data["training_allowed"])

    def test_ambiguous_continuation_is_not_read_as_a_complete_scope(self):
        index = scan(continued(delta=21))
        result = lookup([("scope.pdf",index)],Filters(question="PAX 12 g/t 铜精矿回收率"))
        self.assertEqual(result["total"],1)
        self.assertIsNone(result["answer"])
        self.assertEqual(result["papers"][0]["unread_pages"],[2])

    def test_deferred_group_is_reported_not_silently_dropped(self):
        index = scan(make_page(bad_last=True))
        broad = lookup([("x.pdf",index)],Filters(question="锌精矿回收率"))
        self.assertEqual(broad["total"],1)
        self.assertIsNone(broad["answer"])
        self.assertEqual(broad["pending_matches"],1)
        exact = lookup([("x.pdf",index)],Filters(question="RX-3 锌精矿回收率"))
        self.assertIn("74%",exact["answer"])
        self.assertEqual(exact["pending_matches"],0)

    def test_decimal_dosage_preserves_original_text(self):
        body = deepcopy(BODY)
        body[0][2] = "20.00"
        body[0][1] = "9.0"
        source = scan(grid_pdf(body=body))
        for condition in ("pH=9; 粗选 PAX 20 g/t", "PAX 20.0 g / t; Test=A"):
            data = lookup([("one.pdf",source)],Filters(element="Zn",product="精矿",condition=condition,metric="grade"))
            self.assertEqual(data["total"],1)
            self.assertEqual(data["hits"][0]["conditions"]["RougherPAXdose(g/t)"],"20.00")
        for condition in ("PAX 2 g/t","Test=A;PAX 20.0 kg/t","pH=9.1;PAX 20 g/t"):
            self.assertEqual(lookup([("one.pdf",source)],Filters(condition=condition))["total"],0)

    def test_numeric_sample_ids_are_not_dosages(self):
        from oremind.knowledge import condition_match
        self.assertFalse(condition_match("Test","01","1"))
        self.assertFalse(condition_match("Condition","XY-20.0","XY-20"))
        self.assertTrue(condition_match("Condition","TX-8 40.00 g/t","TX-8 40 g/t"))
        self.assertFalse(condition_match("Condition","TX-8 40.01 g/t","TX-8 40 g/t"))
        self.assertFalse(condition_match("Condition","TX-8 40–60 g/t","60 g/t"))
