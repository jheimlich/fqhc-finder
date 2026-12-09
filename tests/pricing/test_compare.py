import copy
import unittest

from tests.pricing import _paths  # noqa: F401
from tests.pricing.fixtures import VERIFIED_046560, pass_output
from compare import compare_passes, compare_to_verified, normalize_item


def codes(cs):
    return [c.code for c in cs]


class Passes(unittest.TestCase):
    def test_identical_passes_no_concerns(self):
        self.assertEqual(compare_passes("x", pass_output(), pass_output()), [])

    def test_amount_mismatch_names_row_and_values(self):
        b = pass_output()
        b["record"]["fees"][0]["amounts"][1] = 49
        [c] = compare_passes("x", pass_output(), b)
        self.assertEqual((c.code, c.row, c.values), ("amount_mismatch", "Medical, Behavioral", [[36, 48, 60, 72], [36, 49, 60, 72]]))

    def test_per_level_type_mismatch(self):
        a, b = pass_output(), pass_output()
        b["record"]["fees"][0]["types"] = ["flat", "percent_discount", "flat", "flat"]
        [c] = compare_passes("x", a, b)
        self.assertEqual(c.code, "type_mismatch")
        self.assertEqual(c.values, [["flat"] * 4, ["flat", "percent_discount", "flat", "flat"]])

    def test_types_equal_to_type_everywhere_is_no_change(self):
        a, b = pass_output(), pass_output()
        b["record"]["fees"][0]["types"] = ["flat"] * 4
        self.assertEqual(compare_passes("x", a, b), [])

    def test_verified_mixed_row_needs_same_level_types(self):
        v = copy.deepcopy(VERIFIED_046560)
        v["fees"][0]["types"] = ["flat", "percent_discount", "flat", "flat"]
        failures, _ = compare_to_verified(pass_output()["record"], v)
        self.assertEqual(len(failures), 1)

    def test_null_amounts_compare_equal(self):
        a = pass_output()
        a["record"]["fees"][0]["amounts"] = [None, 10, 20, 30]
        self.assertEqual(compare_passes("x", a, copy.deepcopy(a)), [])

    def test_item_wording_is_normalized(self):
        b = pass_output()
        for f in b["record"]["fees"]:
            f["item"] = f["item"].upper().replace(",", " ")
        self.assertEqual(compare_passes("x", pass_output(), b), [])
        self.assertEqual(normalize_item("Initial  Dental, Optometry."), "initial dental optometry")

    def test_different_chosen_doc_is_concern(self):
        b = pass_output(review_overrides={"chosen_doc": "https://example.org/old.pdf"})
        self.assertEqual(codes(compare_passes("x", pass_output(), b)), ["source_mismatch"])

    def test_tier_mismatch(self):
        b = pass_output()
        b["record"]["tiers"][1]["max_fpg"] = 138
        self.assertIn("tier_mismatch", codes(compare_passes("x", pass_output(), b)))

    def test_tier_bound_written_as_x99_matches_whole_number(self):
        a, b = pass_output(), pass_output()
        a["record"]["tiers"][1]["max_fpg"] = 133
        b["record"]["tiers"][1]["max_fpg"] = 132.99  # "100-132.99%" printed on the schedule
        self.assertEqual(compare_passes("x", a, b), [])

    def test_real_tier_difference_still_flagged(self):
        a, b = pass_output(), pass_output()
        b["record"]["tiers"][1]["max_fpg"] = 132
        self.assertIn("tier_mismatch", codes(compare_passes("x", a, b)))

    def test_row_missing(self):
        b = pass_output()
        b["record"]["fees"].pop()
        self.assertEqual(codes(compare_passes("x", pass_output(), b)), ["row_missing"])

    def test_type_and_primary_mismatch(self):
        b = pass_output()
        b["record"]["fees"][0]["type"] = "percent_discount"
        b["record"]["fees"][6]["primary"] = True
        self.assertEqual(sorted(codes(compare_passes("x", pass_output(), b))), ["primary_mismatch", "type_mismatch"])

    def test_service_mapping_difference_is_service_mismatch(self):
        b = pass_output()
        b["record"]["fees"][6]["service"] = "other"  # same row, same prices, different category
        cs = compare_passes("x", pass_output(), b)
        self.assertEqual(codes(cs), ["service_mismatch"])
        self.assertEqual(cs[0].values, ["medical", "other"])

    def test_duplicate_rows_with_different_prices_is_concern(self):
        a, b = pass_output(), pass_output()
        b["record"]["fees"].insert(0, {**b["record"]["fees"][0], "amounts": [999, 999, 999, 999], "primary": False})
        self.assertTrue(compare_passes("x", a, b))  # an extra same-label row in one pass must not vanish

    def test_duplicate_rows_with_same_prices_agree(self):
        a = pass_output()
        a["record"]["fees"].append({**a["record"]["fees"][0], "primary": False, "unit": "per group visit"})
        self.assertEqual(compare_passes("x", a, copy.deepcopy(a)), [])

    def test_labels_and_notes_not_compared(self):
        b = pass_output()
        b["record"]["tiers"][0]["label"] = "Nominal"
        b["record"]["notes"] = "different words"
        b["record"]["fees"][0]["unit"] = "each"
        self.assertEqual(compare_passes("x", pass_output(), b), [])


class Verified(unittest.TestCase):
    def test_verified_reproduced_with_different_split_is_not_failure(self):
        draft = copy.deepcopy(VERIFIED_046560)
        draft["fees"] = [f for f in draft["fees"] if not (f["service"] == "behavioral")]  # one row, not split
        failures, notes = compare_to_verified(draft, VERIFIED_046560)
        self.assertEqual(failures, [])
        self.assertTrue(notes)

    def test_verified_amount_difference_is_failure(self):
        draft = copy.deepcopy(VERIFIED_046560)
        draft["fees"][2]["amounts"][2] = 74
        failures, _ = compare_to_verified(draft, VERIFIED_046560)
        self.assertTrue(failures)

    def test_verified_tier_difference_is_failure(self):
        draft = copy.deepcopy(VERIFIED_046560)
        draft["tiers"][1]["max_fpg"] = 138
        failures, _ = compare_to_verified(draft, VERIFIED_046560)
        self.assertTrue(failures)

    def test_label_difference_with_same_prices_is_note_not_failure(self):
        draft = copy.deepcopy(VERIFIED_046560)
        draft["fees"][6]["item"] = "Chronic Care Mgmt"  # printed label read differently, same prices
        failures, notes = compare_to_verified(draft, VERIFIED_046560)
        self.assertEqual(failures, [])
        self.assertTrue(any("label" in n for n in notes))

    def test_label_difference_with_different_prices_is_failure(self):
        draft = copy.deepcopy(VERIFIED_046560)
        draft["fees"][6]["item"] = "Chronic Care Mgmt"
        draft["fees"][6]["amounts"] = [6, 7, 8, 10]
        failures, _ = compare_to_verified(draft, VERIFIED_046560)
        self.assertTrue(failures)

    def test_exact_copy_has_no_failures_or_notes(self):
        self.assertEqual(compare_to_verified(copy.deepcopy(VERIFIED_046560), VERIFIED_046560), ([], []))


if __name__ == "__main__":
    unittest.main()
