import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tests.pricing import _paths  # noqa: F401
from concerns import Concern
from report import write_report

RESULTS = [
    {"oid": "1", "organization": "Clean Co", "status": "clean", "concerns": [], "draft_path": "pricing/drafts/1.json",
     "cost_usd": 0.1, "headline": {"medical": [25, 35, 45, 50]}},
    {"oid": "2", "organization": "Worry Co", "status": "concerns", "draft_path": "pricing/drafts/2.json", "cost_usd": 0.2,
     "concerns": [Concern("2", "amount_mismatch", "Prices differ (medical).", row="Visit", values=[[1], [2]])], "headline": {}},
    {"oid": "3", "organization": "Same Co", "status": "unchanged", "concerns": [], "draft_path": None, "cost_usd": 0.1, "headline": {}},
    {"oid": "4", "organization": "Empty Co", "status": "no_document", "concerns": [], "draft_path": None, "cost_usd": 0, "headline": {}},
    {"oid": "5", "organization": "Broken Co", "status": "error", "concerns": [Concern("5", "error", "boom")],
     "draft_path": None, "cost_usd": 0, "headline": {}},
]


class Report(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_money_formatting(self):
        rows = [{**RESULTS[0], "headline": {"pharmacy": [5.5, None, "7", 8]}}]
        md, _ = write_report("X", rows, self.tmp, date(2026, 12, 8))
        self.assertIn("pharmacy $5.50 / — / 7 / $8", md.read_text())

    def test_report_sections_in_order_and_json_round_trips(self):
        md, js = write_report("TN", RESULTS, self.tmp, date(2026, 12, 8))
        self.assertEqual((md.name, js.name), ("2026-12-08-TN.md", "2026-12-08-TN.json"))
        text = md.read_text()
        heads = ["Ready to approve", "Concerns", "Unchanged", "No document (needs discovery)", "Errors"]
        pos = [text.index(h) for h in heads]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("1 clean", text)
        self.assertIn("$0.40", text)
        self.assertIn("amount_mismatch", text)
        self.assertIn("medical $25 / $35 / $45 / $50", text)
        data = json.loads(js.read_text())
        self.assertEqual(data["scope"], "TN")
        self.assertEqual(data["results"][1]["concerns"][0]["code"], "amount_mismatch")


if __name__ == "__main__":
    unittest.main()
