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


if __name__ == "__main__":
    unittest.main()
