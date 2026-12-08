import unittest
from datetime import date

from tests.pricing import _paths  # noqa: F401
from build_data import is_stale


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
