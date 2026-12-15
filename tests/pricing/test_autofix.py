"""autofix: the safe, deterministic fixes the verify step applies before any model looks at a draft.

Each case is a real record from pricing/data with the fix a reviewer made this session undone, so the test
shows autofix reaching the same answer on its own. Autofix never changes one number into a different number
and never invents a price: it rounds a tier bound up to the cutoff it obviously means, blanks cells that break
a row's order, and demotes an "Other" headline that would read "$0" or "100% off".
"""
import copy
import glob
import json
import unittest

from tests.pricing import _paths  # noqa: F401
from tests.pricing._paths import ROOT
import autofix
from validate import check


def published(oid):
    return json.loads((ROOT / "pricing" / "data" / f"{oid}.json").read_text(encoding="utf-8"))


def as_draft(rec):
    rec = copy.deepcopy(rec)
    for k in ("verified_by", "verified_on", "review_method", "review_sample", "revised", "revision_note"):
        rec.pop(k, None)
    rec["status"] = "draft"
    return rec


class TierBounds(unittest.TestCase):
    def test_last_tier_199_becomes_200(self):  # 090350 West County: "$30,119" is just under 200%
        d = as_draft(published("090350"))
        d["tiers"][-1]["max_fpg"] = 199
        out, applied = autofix.autofix(d)
        self.assertEqual([t["max_fpg"] for t in out["tiers"]], [100, 133, 166, 200])
        self.assertEqual(len(applied), 1)
        self.assertIn("199", applied[0])

    def test_point_99_bounds_round_up(self):  # 034060 stored 149.99 / 174.99 / 199.99
        d = as_draft(published("034060"))
        for i, v in ((1, 149.99), (2, 174.99), (3, 199.99)):
            d["tiers"][i]["max_fpg"] = v
        out, applied = autofix.autofix(d)
        self.assertEqual([t["max_fpg"] for t in out["tiers"]], [100, 150, 175, 200])
        self.assertEqual(len(applied), 3)

    def test_printed_thirds_and_odd_integers_are_kept(self):
        d = as_draft(published("090350"))
        d["tiers"] = [{"max_fpg": 100}, {"max_fpg": 133.33}, {"max_fpg": 166.67}, {"max_fpg": 200}]
        out, applied = autofix.autofix(d)
        self.assertEqual([t["max_fpg"] for t in out["tiers"]], [100, 133.33, 166.67, 200])
        self.assertEqual(applied, [])

    def test_middle_integer_bounds_need_the_source(self):
        # 066570's 149/179 were wrong, but only its dollar limits showed it; 020560 really prints 119/139/159/179.
        d = as_draft(published("066570"))
        d["tiers"][1]["max_fpg"], d["tiers"][2]["max_fpg"] = 149, 179
        out, applied = autofix.autofix(d)
        self.assertEqual([t["max_fpg"] for t in out["tiers"]][1:3], [149, 179])
        self.assertEqual(applied, [])

    def test_rounding_never_collides_with_the_next_tier(self):
        d = as_draft(published("090350"))
        d["tiers"] = [{"max_fpg": 100}, {"max_fpg": 149.99}, {"max_fpg": 150}, {"max_fpg": 200}]
        for f in d["fees"]:
            f["amounts"] = f["amounts"][:4]
        out, applied = autofix.autofix(d)
        self.assertEqual(out["tiers"][1]["max_fpg"], 149.99)
        self.assertEqual(applied, [])


class OutOfSequence(unittest.TestCase):
    def test_single_dip_is_blanked(self):  # 02E01074: Category C printed $35 between $60 and $65
        d = as_draft(published("02E01074"))
        d["fees"][8]["amounts"] = [55, 60, 35, 65]
        out, applied = autofix.autofix(d)
        self.assertEqual(out["fees"][8]["amounts"], [55, 60, None, 65])
        self.assertEqual(len(applied), 1)
        self.assertIn("Adult Periodic", applied[0])
        self.assertIn("out of sequence", out["notes"])

    def test_ambiguous_pair_blanks_both(self):  # 05E00466 D1510: $100 then $88; either could be the typo
        d = as_draft(published("05E00466"))
        d["fees"][21]["amounts"] = [63, 100, 88, 175, 213]
        out, _ = autofix.autofix(d)
        self.assertEqual(out["fees"][21]["amounts"], [63, None, None, 175, 213])

    def test_unambiguous_spike_is_blanked(self):  # 05E00466 D1550: $75 where $44 comes next
        d = as_draft(published("05E00466"))
        d["fees"][27]["amounts"] = [6, 75, 44, 63, 81]
        out, _ = autofix.autofix(d)
        self.assertEqual(out["fees"][27]["amounts"], [6, None, 44, 63, 81])

    def test_percent_discount_must_not_rise(self):
        d = as_draft(published("034060"))  # fees[1] is a plain percent-off row: 60/50/40/30
        d["fees"][1]["amounts"] = [60, 50, 55, 30]
        out, _ = autofix.autofix(d)
        self.assertEqual(out["fees"][1]["amounts"], [60, None, None, 30])

    def test_nulls_are_ignored_and_equal_steps_are_fine(self):
        d = as_draft(published("02E01074"))
        d["fees"][8]["amounts"] = [55, None, 55, 65]
        out, applied = autofix.autofix(d)
        self.assertEqual(out["fees"][8]["amounts"], [55, None, 55, 65])
        self.assertEqual(applied, [])

    def test_rows_with_mixed_level_types_are_left_alone(self):
        d = as_draft(published("040650"))
        mixed = [f for f in d["fees"] if isinstance(f.get("types"), list) and len(set(f["types"])) > 1]
        self.assertTrue(mixed)
        before = copy.deepcopy([f["amounts"] for f in mixed])
        out, _ = autofix.autofix(d)
        after = [f["amounts"] for f in out["fees"] if isinstance(f.get("types"), list) and len(set(f["types"])) > 1]
        self.assertEqual(before, after)


class OtherHeadline(unittest.TestCase):
    def test_all_zero_other_headline_is_demoted(self):  # 09E00524 "Ancillary Visit" $0 everywhere
        d = as_draft(published("09E00524"))
        row = next(f for f in d["fees"] if f["item"] == "Ancillary Visit")
        row["primary"] = True
        out, applied = autofix.autofix(d)
        r = next(f for f in out["fees"] if f["item"] == "Ancillary Visit")
        self.assertFalse(r.get("primary"))
        self.assertEqual(r["amounts"], [0, 0, 0, 0, 0])  # the printed numbers stay
        self.assertEqual(len(applied), 1)

    def test_hundred_percent_off_other_headline_is_demoted(self):  # 098820 "Discount by Category"
        d = as_draft(published("098820"))
        d["fees"].insert(0, {"service": "other", "item": "Discount by Category", "type": "percent_discount",
                             "amounts": [100, 80, 60, 40, 20], "primary": True})
        out, _ = autofix.autofix(d)
        self.assertFalse(out["fees"][0].get("primary"))

    def test_real_other_services_keep_their_headline(self):  # 04E01069 X-rays, 09E01489 acupuncture $0-$3
        for oid in ("04E01069", "09E01489"):
            d = as_draft(published(oid))
            out, applied = autofix.autofix(d)
            self.assertEqual(out, d, oid)
            self.assertEqual(applied, [], oid)

    def test_zero_headline_in_a_named_service_is_kept(self):  # 090660 lab $0 at every level is real
        d = as_draft(published("090660"))
        out, applied = autofix.autofix(d)
        self.assertEqual(applied, [])


class Safety(unittest.TestCase):
    def test_input_is_not_mutated(self):
        d = as_draft(published("02E01074"))
        d["fees"][8]["amounts"] = [55, 60, 35, 65]
        snapshot = copy.deepcopy(d)
        autofix.autofix(d)
        self.assertEqual(d, snapshot)

    def test_never_changes_a_number_into_another_number(self):
        d = as_draft(published("05E00466"))
        d["fees"][21]["amounts"] = [63, 100, 88, 175, 213]
        d["fees"][27]["amounts"] = [6, 75, 44, 63, 81]
        out, _ = autofix.autofix(d)
        for a, b in zip(d["fees"], out["fees"]):
            for x, y in zip(a["amounts"], b["amounts"]):
                self.assertIn(y, (x, None))

    def test_fixed_records_still_validate(self):
        d = as_draft(published("034060"))
        d["tiers"][1]["max_fpg"] = 149.99
        out, _ = autofix.autofix(d)
        self.assertEqual(check(out, published=False), [])

    def test_published_records_need_no_autofix(self):
        """Every reviewed record in pricing/data is already in the shape autofix produces.
        04E01545 (Kentucky, approved before this rule) shows 'Other: 100% off' and is the one known exception."""
        changed = []
        for p in sorted(glob.glob(str(ROOT / "pricing" / "data" / "*.json"))):
            with open(p, encoding="utf-8") as fh:
                rec = json.load(fh)
            _, applied = autofix.autofix(as_draft(rec))
            if applied:
                changed.append(rec["oid"])
        self.assertEqual(changed, ["04E01545"])


if __name__ == "__main__":
    unittest.main()
