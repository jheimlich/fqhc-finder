import unittest

from tests.pricing import _paths  # noqa: F401
from accuracy import gate


def res(status, codes=(), cost=0.2):
    return {"status": status, "cost_usd": cost, "concerns": [{"code": c} for c in codes]}


GOOD_VERIFIED = [("046560", [], []), ("0417140", [], ["headline flag differs"])]


class Gate(unittest.TestCase):
    def test_gate_passes_at_80_percent(self):
        report = {"results": [res("clean")] * 4 + [res("concerns", ["amount_mismatch"])]}
        g = gate(GOOD_VERIFIED, report)
        self.assertEqual((g["verified_ok"], g["agreement_rate"], g["docs"], g["pass"]), (True, 0.8, 5, True))
        self.assertAlmostEqual(g["cost_per_doc"], 0.2)

    def test_gate_fails_below_80_percent(self):
        report = {"results": [res("clean")] * 3 + [res("concerns", ["tier_mismatch"])] * 2}
        self.assertFalse(gate(GOOD_VERIFIED, report)["pass"])

    def test_gate_fails_when_verified_record_not_reproduced(self):
        report = {"results": [res("clean")] * 5}
        g = gate([("046560", ["tiers differ"], [])], report)
        self.assertEqual((g["verified_ok"], g["pass"]), (False, False))

    def test_gate_ignores_no_document_orgs_in_rate(self):
        report = {"results": [res("clean"), res("unchanged"), res("no_document", cost=0), res("error", ["error"], cost=0)]}
        g = gate(GOOD_VERIFIED, report)
        self.assertEqual((g["docs"], g["agreement_rate"]), (2, 1.0))

    def test_rule_concerns_do_not_count_as_disagreement(self):
        report = {"results": [res("concerns", ["no_effective_date", "omitted_content"])]}
        self.assertEqual(gate(GOOD_VERIFIED, report)["agreement_rate"], 1.0)

    def test_no_verified_records_cannot_pass(self):
        self.assertFalse(gate([], {"results": [res("clean")]})["pass"])


if __name__ == "__main__":
    unittest.main()
