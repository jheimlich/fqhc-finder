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


if __name__ == "__main__":
    unittest.main()
