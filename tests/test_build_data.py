"""Tests for scripts/build_data.py helpers."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402


class Cities(unittest.TestCase):
    def test_blank_city_names_are_skipped(self):
        pts = {", FM": [(6.9, 158.2)], "  , XX": [(1.0, 2.0)], "Kolonia, FM": [(6.96, 158.2), (6.98, 158.22)]}
        self.assertEqual(bd.city_index(pts), {"Kolonia, FM": [6.97, 158.21]})

    def test_sorted_centroids(self):
        out = bd.city_index({"B, TN": [(1, 1)], "A, TN": [(2, 2), (4, 4)]})
        self.assertEqual(list(out), ["A, TN", "B, TN"])
        self.assertEqual(out["A, TN"], [3.0, 3.0])


class Phones(unittest.TestCase):
    def test_placeholders_from_hrsa_are_no_phone(self):
        # Real values from the HRSA sites file.
        for p in ["0000000000", "502-000-0000", "999-999-9999", "606-000-0000", "337-000-0000", "979-000-0000",
                  "(000) 000-0000", "(999) 999-9999", "1-606-000-0000", "000-555-1234", "999-555-1234",
                  "606-000-0000 x12"]:
            self.assertEqual(bd.clean_phone(p), "", p)

    def test_real_numbers_kept(self):
        self.assertEqual(bd.clean_phone("615-555-1234"), "(615) 555-1234")
        self.assertEqual(bd.clean_phone("1 (606) 900-0000"), "(606) 900-0000")
        self.assertEqual(bd.clean_phone("719-555-0000"), "(719) 555-0000")
        self.assertEqual(bd.clean_phone("215-985-4448 x54448"), "215-985-4448 x54448")
        self.assertEqual(bd.clean_phone(""), "")


if __name__ == "__main__":
    unittest.main()
