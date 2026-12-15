"""outreach.py --month: one short plain-text email per CONTACT center, written to .cache/pricing/outreach/.
It drafts only: it never sends anything and has no way to (no mail, network or Gmail code)."""
import contextlib
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from tests.pricing._paths import ROOT
import outreach

MONTH = "2026-12"


class Tree:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for d in ("data", "rejected", "reviews"):
            (self.root / "pricing" / d).mkdir(parents=True)
        res = {
            "100001": {"oid": "100001", "organization": "Valley Health Center", "verdict": "CONTACT",
                       "ask": "the income (FPL) range for each level A-D", "reason": "No income ranges."},
            "100002": {"oid": "100002", "organization": "Hill Clinic", "verdict": "NEEDS_HUMAN", "reason": "x"},
            "100003": {"oid": "100003", "organization": "River Clinic", "verdict": "CONTACT", "ask": ""},
            "100004": {"oid": "100004", "organization": "Done Clinic", "verdict": "CONTACT", "ask": "x"},
        }
        (self.root / "pricing" / "reviews" / "ZZ-verify.json").write_text(
            json.dumps({"state": "ZZ", "published": None, "results": res}))
        (self.root / "pricing" / "data" / "100004.json").write_text("{}")  # since published
        cdir = self.root / ".cache" / "pricing" / "candidates"
        cdir.mkdir(parents=True)
        (cdir / "100001.json").write_text(json.dumps({"oid": "100001", "websites": ["https://valleyhealth.org"]}))
        self.out = self.root / ".cache" / "pricing" / "outreach"

    def run(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = outreach.main(["--month", *args], root=self.root, today=date(2026, 12, 16))
        return code, buf.getvalue()


class Outreach(unittest.TestCase):
    def setUp(self):
        self.t = Tree()
        self.addCleanup(self.t.tmp.cleanup)

    def test_one_email_per_open_contact_item(self):
        code, _ = self.t.run()
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in self.t.out.glob("*.txt")), ["100001.txt", "100003.txt"])

    def test_email_asks_for_the_schedule_with_income_ranges(self):
        self.t.run()
        text = (self.t.out / "100001.txt").read_text()
        self.assertIn("Subject:", text)
        self.assertIn("Valley Health Center", text)
        self.assertIn("sliding fee", text.lower())
        self.assertIn("income", text.lower())
        self.assertIn("the income (FPL) range for each level A-D", text)
        self.assertIn("https://valleyhealth.org", text)  # where to find the address, for the person sending
        self.assertIn("[Your name]", text)
        self.assertNotIn("@gmail.com", text)
        self.assertLess(len(text.split()), 220)

    def test_default_ask_when_none_given(self):
        self.t.run()
        self.assertIn("each level", (self.t.out / "100003.txt").read_text())

    def test_month_index_lists_new_drafts_and_rerun_keeps_edits(self):
        self.t.run()
        index = (self.t.out / f"{MONTH}.md").read_text()
        self.assertIn("100001", index)
        self.assertIn("100003", index)
        (self.t.out / "100001.txt").write_text("edited by hand")
        _, out = self.t.run()
        self.assertEqual((self.t.out / "100001.txt").read_text(), "edited by hand")
        self.assertIn("0 new", out)

    def test_explicit_month(self):
        self.t.run("2027-01")
        self.assertTrue((self.t.out / "2027-01.md").exists())

    def test_cannot_send(self):
        src = (ROOT / "scripts" / "pricing" / "outreach.py").read_text()
        for forbidden in ("smtplib", "urllib", "requests", "gmail", "subprocess", "http.client"):
            self.assertNotIn(forbidden, src.lower().replace("gmail.com", ""))


if __name__ == "__main__":
    unittest.main()
