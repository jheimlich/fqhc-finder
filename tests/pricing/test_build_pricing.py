import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from tests.pricing import _paths  # noqa: F401
import build_data
from build_data import is_stale


class PublishedFields(unittest.TestCase):
    def test_per_level_types_are_published(self):
        rec = {"oid": "046560", "organization": "T", "status": "verified", "effective": "2026-07-22", "fpg_year": 2026,
               "source_url": "https://e.org/f.pdf", "retrieved": "2026-12-08", "verified_by": "x",
               "verified_on": "2026-12-08", "revised": "2026-12-09", "revision_note": "Row format changed.",
               "tiers": [{"max_fpg": 100}, {"max_fpg": 200}],
               "fees": [{"service": "dental", "item": "Crown", "primary": True, "type": "flat",
                         "types": ["flat", "percent_discount"], "amounts": [350, 50]}]}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pricing" / "data").mkdir(parents=True)
            (Path(d) / "pricing" / "data" / "046560.json").write_text(json.dumps(rec))
            with mock.patch.object(build_data, "ROOT", Path(d)):
                out = build_data.build_pricing({"046560"})
        self.assertEqual(out["046560"]["fees"][0]["types"], ["flat", "percent_discount"])
        self.assertNotIn("revision_note", out["046560"])


class Staleness(unittest.TestCase):
    def test_stale_by_age(self):
        self.assertIs(is_stale(date(2025, 1, 1), 2026, date(2026, 12, 8)), True)

    def test_fresh(self):
        self.assertIs(is_stale(date(2026, 7, 22), 2026, date(2026, 12, 8)), False)

    def test_stale_by_fpg_after_feb15(self):
        self.assertIs(is_stale(date(2026, 7, 22), 2026, date(2027, 2, 15)), True)

    def test_not_stale_by_fpg_before_feb15(self):
        self.assertIs(is_stale(date(2026, 7, 22), 2026, date(2027, 2, 14)), False)


if __name__ == "__main__":
    unittest.main()
