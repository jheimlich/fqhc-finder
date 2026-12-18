import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reports  # noqa: E402

OPEN = [
    {"id": 7, "day": "2026-12-18", "oid": "012070", "kind": "price", "note": "Visit is $40, not $25", "url": "",
     "email": "", "lang": "en"},
    {"id": 8, "day": "2026-12-18", "oid": "05E01424", "kind": "schedule", "note": "",
     "url": "https://clinic.org/sfs.pdf", "email": "staff@clinic.org", "lang": "es"},
]


class Reports(unittest.TestCase):
    def test_lines_show_each_open_report_without_the_email(self):
        out = "\n".join(reports.lines(OPEN))
        self.assertIn("2 open", out)
        self.assertIn("#7 2026-12-18 012070 wrong price: Visit is $40, not $25", out)
        self.assertIn("#8 2026-12-18 05E01424 schedule sent (es): https://clinic.org/sfs.pdf [wants a reply]", out)
        self.assertNotIn("staff@clinic.org", out, "emails are shown only by --show")

    def test_no_reports(self):
        self.assertEqual(reports.lines([]), ["Reports from visitors: none open."])

    def test_resolve_erases_the_email_and_only_takes_integer_ids(self):
        sql = reports.resolve_sql([8, 9], "2026-12-18")
        self.assertEqual(sql, "UPDATE reports SET status = 'resolved', resolved = '2026-12-18', email = '' "
                              "WHERE id IN (8, 9) AND status = 'open'")
        with self.assertRaises(ValueError):
            reports.resolve_sql(["8; DROP TABLE reports"], "2026-12-18")

    def test_open_reports_queries_open_rows(self):
        seen = []
        got = reports.open_reports(query=lambda sql: seen.append(sql) or OPEN)
        self.assertEqual(got, OPEN)
        self.assertIn("WHERE status = 'open'", seen[0])

    def test_digest_section_survives_wrangler_failing(self):
        def boom(sql):
            raise SystemExit("wrangler failed (not logged in)")
        out = reports.digest_lines(query=boom)
        self.assertEqual(len(out), 1)
        self.assertIn("couldn't check", out[0])


if __name__ == "__main__":
    unittest.main()
