"""Additional checks for the local terminal workflow and private decision metadata."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oremind.data.local import review
from test_data import new_store, paper, lab


class ReviewChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = new_store(Path(tmp.name))
        self.key = lab()[0]["id"]
        self.db.stage(lab())

    def test_reopen_starts_a_new_version(self):
        self.db.decide("lab",self.key,1,"reject","R","synthetic test")
        result = self.db.decide("lab",self.key,1,"reopen","R","need a second review")
        self.assertEqual(result["revision"],2)
        self.assertEqual(result["state"],"pending")
        self.assertEqual([x["state"] for x in self.db.history("lab",self.key)["versions"]],["pending","rejected"])
        with self.assertRaises(ValueError):
            self.db.export("lab",{self.key:2})

    def test_approval_requires_confirmation(self):
        for final, expected in (("no","pending"),("YES","approved")):
            with patch("sys.stdin.isatty",return_value=True),patch("sys.stdout.isatty",return_value=True), \
                    patch("builtins.input",side_effect=["1","Reviewer-Q","Synthetic-only note",final]), \
                    patch("builtins.print"):
                review(self.db,"lab",self.key,1)
            data = self.db.history("lab",self.key)
            self.assertEqual(data["versions"][0]["state"],expected)
            self.assertNotIn("Reviewer-Q",str(data))
        self.assertIn("Synthetic-only note",str(self.db.history("lab",self.key,private=True)))

    def test_approval_cannot_be_reopened_without_revocation(self):
        self.db.decide("lab",self.key,1,"approve","R","synthetic")
        with self.assertRaises(ValueError):
            self.db.decide("lab",self.key,1,"reopen","R","try")
        self.db.decide("lab",self.key,1,"revoke","R","withdraw")
        self.db.decide("lab",self.key,1,"reopen","R","new review")
        with self.assertRaises(ValueError):
            self.db.export("lab",{self.key:1})

    def test_paper_revision_preserves_basis_warning(self):
        row = paper()[0]
        self.db.stage([row])
        self.db.decide("paper",row["id"],1,"approve","R","synthetic only")
        r = self.db.export("paper",{row["id"]:1})
        self.assertIn("unknown_basis",r["records"][0]["record"]["flags"])
        self.assertFalse(r["training_allowed"])
