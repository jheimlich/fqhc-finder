import contextlib
import io
import unittest

from tests.pricing import _paths  # noqa: F401
from review import show

REC = {"oid": "046560", "organization": "Test", "source_url": "https://e.org/f.pdf", "effective": "2026-01-01",
       "fpg_year": 2026, "tiers": [{"max_fpg": 100}, {"max_fpg": 150}, {"max_fpg": 200}],
       "fees": [{"service": "dental", "item": "Crown", "type": "percent_discount",
                 "types": ["flat", "percent_discount", "percent_discount"], "amounts": [350, 50, 40]}]}


class Table(unittest.TestCase):
    def test_each_cell_uses_its_level_type(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            show(REC)
        line = next(ln for ln in buf.getvalue().splitlines() if "Crown" in ln)
        self.assertIn("$350", line)
        self.assertIn("50% off", line)
        self.assertIn("40% off", line)
        self.assertNotIn("350% off", line)


if __name__ == "__main__":
    unittest.main()
