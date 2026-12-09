import unittest

from tests.pricing import _paths  # noqa: F401
from validate import check

BASE = {
    "oid": "046560", "organization": "Test Health", "status": "draft", "effective": "2026-07-22",
    "fpg_year": 2026, "source_url": "https://example.org/fees.pdf", "retrieved": "2026-12-08",
    "tiers": [{"max_fpg": 100}],
    "fees": [{"service": "medical", "item": "Visit", "type": "flat", "amounts": [20]}],
}
PUB = {**BASE, "status": "verified", "verified_on": "2026-12-08"}


class NewProvenanceFields(unittest.TestCase):
    def test_accepts_new_provenance_fields(self):
        rec = {**BASE, "source_sha256": "a" * 64, "source_kind": "hrsa_foia", "found_on": "https://x.org/fees"}
        self.assertEqual(check(rec, published=False), [])

    def test_rejects_bad_source_kind(self):
        self.assertTrue(any(e.startswith("source_kind") for e in check({**BASE, "source_kind": "web"}, False)))

    def test_rejects_bad_sha(self):
        self.assertTrue(any(e.startswith("source_sha256") for e in check({**BASE, "source_sha256": "xyz"}, False)))

    def test_rejects_non_url_found_on(self):
        self.assertTrue(any(e.startswith("found_on") for e in check({**BASE, "found_on": "x.org"}, False)))


class VerifiedByFormats(unittest.TestCase):
    def test_github_username(self):
        self.assertEqual(check({**PUB, "verified_by": "jheimlich"}, True), [])

    def test_employee_domain(self):
        self.assertEqual(check({**PUB, "verified_by": "employee:christcommunityhealth.org"}, True), [])

    def test_employee_without_dot_rejected(self):
        self.assertTrue(any(e.startswith("verified_by") for e in check({**PUB, "verified_by": "employee:nodot"}, True)))


MIXED_TIERS = [{"max_fpg": 100}, {"max_fpg": 150}, {"max_fpg": 200}]


def mixed(**fee):
    row = {"service": "dental", "item": "Crown", "type": "percent_discount",
           "types": ["flat", "percent_discount", "percent_discount"], "amounts": [350, 50, 40]}
    row.update(fee)
    return {**BASE, "tiers": MIXED_TIERS, "fees": [row]}


class PerLevelTypes(unittest.TestCase):
    def test_mixed_row_is_valid(self):
        self.assertEqual(check(mixed(), False), [])

    def test_types_must_match_amounts_length(self):
        errs = check(mixed(types=["flat", "percent_discount"]), False)
        self.assertTrue(any("types has 2 values" in e for e in errs), errs)

    def test_types_values_checked(self):
        errs = check(mixed(types=["flat", "percent", "percent_discount"]), False)
        self.assertTrue(any("types[1]" in e for e in errs), errs)

    def test_types_must_be_a_list(self):
        self.assertTrue(any(".types" in e for e in check(mixed(types="flat"), False)))

    def test_type_is_the_majority_level_type(self):
        errs = check(mixed(type="flat"), False)
        self.assertTrue(any("type must be 'percent_discount'" in e for e in errs), errs)

    def test_tie_goes_to_first_level(self):
        row = {"service": "dental", "item": "Crown", "types": ["flat", "percent_discount"], "amounts": [20, 50]}
        rec = {**BASE, "tiers": MIXED_TIERS[:2]}
        bad = check({**rec, "fees": [{**row, "type": "percent_discount"}]}, False)
        self.assertTrue(any("type must be 'flat'" in e for e in bad), bad)
        self.assertEqual(check({**rec, "fees": [{**row, "type": "flat"}]}, False), [])

    def test_majority_ignores_null_levels(self):
        self.assertEqual(check(mixed(type="flat", amounts=[350, None, 40], types=["flat", "percent_discount", "flat"]), False), [])

    def test_percent_limit_applies_per_level(self):
        errs = check(mixed(amounts=[350, 150, 40]), False)
        self.assertTrue(any("amounts[1] is a percent" in e for e in errs), errs)
        self.assertFalse(any("amounts[0]" in e for e in errs), errs)

    def test_identical_types_allowed(self):
        self.assertEqual(check(mixed(type="flat", types=["flat"] * 3), False), [])


class Revision(unittest.TestCase):
    def test_revised_and_note_accepted(self):
        rec = {**PUB, "verified_by": "x", "revised": "2026-12-09", "revision_note": "Row format changed."}
        self.assertEqual(check(rec, True), [])

    def test_revised_must_be_a_date(self):
        self.assertTrue(any(e.startswith("revised") for e in check({**BASE, "revised": "soon"}, False)))


if __name__ == "__main__":
    unittest.main()
