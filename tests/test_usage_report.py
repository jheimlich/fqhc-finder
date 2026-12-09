import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import usage_report  # noqa: E402


def data(**over):
    d = {"by_state": [], "gaps_zip3": [], "no_prices_zip3": [], "clicks_by_state": [], "totals": []}
    d.update(over)
    return d


class Report(unittest.TestCase):
    def test_report_ranks_gaps(self):
        md = usage_report.build_report(data(gaps_zip3=[
            {"zip3": "372", "state": "TN", "searches": 50, "none": 0},
            {"zip3": "418", "state": "KY", "searches": 20, "none": 15},
        ]), "2026-11-09", "2026-12-09")
        section = md.split("Searches that found no center")[1].split("##")[0]
        self.assertIn("418", section)
        self.assertIn("15 of 20 (75%)", section)
        self.assertNotIn("372", section)

    def test_report_totals_headline(self):
        md = usage_report.build_report(data(totals=[
            {"event": "search", "n": 12400}, {"event": "call", "n": 3100}, {"event": "view", "n": 20000}]),
            "2026-11-09", "2026-12-09")
        head = md.splitlines()[2]
        self.assertIn("12,400 searches", head)
        self.assertIn("3,100 calls", head)

    def test_report_empty(self):
        md = usage_report.build_report(data(), "2026-11-09", "2026-12-09")
        self.assertIn("No counts yet", md)


class Query(unittest.TestCase):
    def test_query_builds_wrangler_command_and_parses(self):
        seen = {}

        def runner(argv, **kw):
            seen["argv"] = argv
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps([{"results": [{"a": 1}]}]), stderr="")
        self.assertEqual(usage_report.query("SELECT 1", runner=runner), [{"a": 1}])
        for part in ["d1", "execute", "fqhc-counts", "--remote", "--json"]:
            self.assertIn(part, seen["argv"])

    def test_query_failure_is_readable(self):
        def runner(argv, **kw):
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="Not logged in")
        with self.assertRaises(SystemExit) as cm:
            usage_report.query("SELECT 1", runner=runner)
        self.assertIn("wrangler@4 login", str(cm.exception))

    def test_since_must_be_a_date(self):
        with self.assertRaises(SystemExit):
            usage_report.main(["--since", "1; DROP TABLE counts"])


if __name__ == "__main__":
    unittest.main()
