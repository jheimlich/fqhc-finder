import copy
import json
import unittest
from datetime import date

from tests.pricing import _paths  # noqa: F401
from tests.pricing._paths import ROOT
from tests.pricing.fixtures import VERIFIED_046560
from rules import HEADLINE_LIMIT, current_guideline_year, rule_checks

FPG = json.loads((ROOT / "pricing" / "fpg.json").read_text(encoding="utf-8"))
REVIEW = {"chosen_doc": VERIFIED_046560["source_url"], "effective_stated": True, "fpg_base_seen": 15960, "omitted": []}
CTX = {"state": "TN", "websites": ["https://www.lifespanhealth.com"], "found_on": None,
       "source_kind": "center_site", "today": date(2026, 12, 8), "fpg": FPG}


def rec(**over):
    r = copy.deepcopy(VERIFIED_046560)
    for k in ("status", "verified_by", "verified_on"):
        r.pop(k, None)
    r["status"] = "draft"
    r.update(over)
    return r


def codes(record=None, review=None, ctx=None):
    return [c.code for c in rule_checks("046560", record or rec(), {**REVIEW, **(review or {})}, {**CTX, **(ctx or {})})]


class Rules(unittest.TestCase):
    def test_clean_record_has_no_concerns(self):
        self.assertEqual(codes(), [])

    def test_invalid_record(self):
        r = rec()
        r["fees"][0]["amounts"] = [1, 2]
        self.assertIn("invalid_record", codes(r))

    def test_fpg_year_behind(self):
        self.assertEqual(codes(rec(fpg_year=2025), review={"fpg_base_seen": None}), ["fpg_year_behind"])

    def test_fpg_year_behind_ok_for_foia(self):
        self.assertEqual(codes(rec(fpg_year=2025), review={"fpg_base_seen": None}, ctx={"source_kind": "hrsa_foia"}), [])

    def test_current_guideline_year(self):
        self.assertEqual(current_guideline_year(date(2027, 2, 14)), 2026)
        self.assertEqual(current_guideline_year(date(2027, 2, 15)), 2027)

    def test_fpg_income_mismatch(self):
        self.assertEqual(codes(review={"fpg_base_seen": 15650}), ["fpg_income_mismatch"])

    def test_fpg_year_missing_from_table(self):
        self.assertIn("fpg_income_mismatch", codes(rec(fpg_year=2030)))

    def test_alaska_uses_ak_base(self):
        self.assertEqual(codes(review={"fpg_base_seen": 19950}, ctx={"state": "AK"}), [])

    def test_no_effective_date(self):
        self.assertEqual(codes(review={"effective_stated": False}), ["no_effective_date"])

    def test_tier_bounds(self):
        r = rec()
        r["tiers"][-1]["max_fpg"] = 250
        self.assertEqual(codes(r), ["tier_bounds"])

    def test_not_monotonic_flat(self):
        r = rec()
        r["fees"][2]["amounts"] = [25, 31, 29, 59]
        self.assertEqual(codes(r), ["not_monotonic"])

    def test_not_monotonic_percent_discount(self):
        r = rec()
        r["fees"].append({"service": "lab", "item": "Labs", "type": "percent_discount", "amounts": [100, 75, 80, 25]})
        self.assertEqual(codes(r), ["not_monotonic"])

    def test_monotonic_skips_nulls(self):
        r = rec()
        r["fees"][6]["amounts"] = [None, 10, None, 20]
        self.assertEqual(codes(r), [])

    def test_monotonic_within_each_type_only(self):
        r = rec()
        r["fees"].append({"service": "dental", "item": "Crown", "type": "percent_discount",
                          "types": ["flat", "percent_discount", "percent_discount", "percent_discount"],
                          "amounts": [350, 50, 40, 30]})
        self.assertEqual(codes(r), [])
        r["fees"][-1]["amounts"] = [350, 40, 50, 30]
        self.assertEqual(codes(r), ["not_monotonic"])

    def test_headline_high_only_counts_flat_levels(self):
        r = rec()
        r["fees"][0].update(type="percent_discount", types=["flat"] + ["percent_discount"] * 3, amounts=[36, 80, 60, 40])
        self.assertEqual(codes(r), [])
        r["fees"][0]["amounts"] = [HEADLINE_LIMIT + 1, 80, 60, 40]
        self.assertEqual(codes(r), ["headline_high"])

    def test_headline_high(self):
        r = rec()
        r["fees"][0]["amounts"] = [36, 48, 60, HEADLINE_LIMIT + 1]
        self.assertEqual(codes(r), ["headline_high"])

    def test_off_domain_source(self):
        self.assertEqual(codes(rec(source_url="https://elsewhere.com/fees.pdf")), ["off_domain_source"])

    def test_webflow_cdn_ok_when_found_on_own_site(self):
        ctx = {"websites": ["https://www.christcommunityhealth.org"],
               "found_on": "https://www.christcommunityhealth.org/patients/fees"}
        r = rec(source_url="https://cdn.prod.website-files.com/5e62/fees.pdf")
        self.assertEqual(codes(r, ctx=ctx), [])

    def test_subdomain_and_hrsa_ok(self):
        self.assertEqual(codes(rec(source_url="https://files.lifespanhealth.com/a.pdf")), [])
        self.assertEqual(codes(rec(source_url="https://bphc.hrsa.gov/a.pdf")), [])

    def test_omitted_content(self):
        self.assertEqual(codes(review={"omitted": ["page 2 pharmacy"]}), ["omitted_content"])


if __name__ == "__main__":
    unittest.main()
