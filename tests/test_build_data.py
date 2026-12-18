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


GAZ = "\n".join([
    "USPS\tGEOID\tANSICODE\tNAME\tLSAD\tFUNCSTAT\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG       ",
    "TX\t4845384\t02411057\tMcAllen city\t25\tA\t1\t1\t1\t1\t26.224966\t-98.246083   ",
    "NV\t3223500\t02410435\tEly city\t25\tA\t1\t1\t1\t1\t39.264928\t-114.870868",
    "NV\t3273600\t02409333\tTonopah CDP\t57\tS\t1\t1\t1\t1\t38.08216\t-117.224586",
    "TN\t4752006\t02405092\tNashville-Davidson metropolitan government (balance)\t00\tF\t1\t1\t1\t1\t36.17\t-86.78",
    "NV\t3209700\t02409977\tCarson City\t25\tA\t1\t1\t1\t1\t39.15\t-119.74",
    "PR\t7273325\t02414052\tPeñuelas zona urbana\t62\tS\t1\t1\t1\t1\t18.05\t-66.72",
    "TN\t4752000\t00000000\tMemphis city\t25\tA\t1\t1\t1\t1\t35.1\t-89.9",
])


class PlacesTest(unittest.TestCase):
    """Towns with no health center (McAllen, TX; Ely, NV) must still be searchable: the Census place list fills in
    behind the health-center cities, sharded by first letter so a phone loads one small file."""

    def test_place_names_lose_their_census_suffix_and_shard_by_first_letter(self):
        shards = bd.place_shards(GAZ, existing={"Memphis, TN"})
        self.assertEqual(shards["m"], {"McAllen, TX": [26.225, -98.2461]})
        self.assertEqual(shards["e"], {"Ely, NV": [39.2649, -114.8709]})
        self.assertEqual(shards["t"], {"Tonopah, NV": [38.0822, -117.2246]})
        self.assertIn("Nashville-Davidson, TN", shards["n"])
        self.assertIn("Carson City, NV", shards["c"])  # a name that ends in "City" keeps it
        self.assertIn("Peñuelas, PR", shards["p"])      # sharded by the folded letter

    def test_health_center_cities_win_over_places_of_the_same_name(self):
        shards = bd.place_shards(GAZ, existing={"Mcallen, TX"})  # HRSA spelling, case differs
        self.assertNotIn("McAllen, TX", shards.get("m", {}))
