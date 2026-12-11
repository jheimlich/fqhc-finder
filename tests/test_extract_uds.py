import unittest

from scripts.services.extract_uds import SERVICE_COLUMNS, main, merge, services_from_rows

# One (code, label) per column the extractor reads, in SERVICE_COLUMNS order.
COLS = [(code, f"{word} -Patients (c)" if word == "Patients (c)" else f"Total {word} Services-Patients (c)")
        for _, cols in SERVICE_COLUMNS for code, word in cols]
CODES = ["BHCMISID", "GrantNumber"] + [c for c, _ in COLS]
LABELS = [None, None] + [l for _, l in COLS]


def row(oid, **vals):
    """A data row with every column 0 except the codes given (e.g. T5_L15_Cc=120)."""
    return (oid, "H80") + tuple(vals.get(c, 0) for c, _ in COLS)


class ServicesFromRows(unittest.TestCase):
    def test_offered_when_positive(self):
        out = services_from_rows(CODES, LABELS, [row("041960", T5_L15_Cc=120, T5_L19_Cc=0, T5_L20_Cc=5,
                                                     T5_L21_Cc="0", T5_L22d_Cc=None, T5_L23_Ca=1.5)])
        self.assertEqual(out, {"041960": ["medical", "mental_health", "pharmacy"]})

    def test_withheld_is_none(self):
        out = services_from_rows(CODES, LABELS, [("041960", "H80") + ("---",) * len(COLS)])
        self.assertEqual(out, {"041960": None})

    def test_small_count_marker_is_offered(self):
        # HRSA: "--" = 1-15 patients (suppressed count), not withheld.
        out = services_from_rows(CODES, LABELS, [row("098790", T5_L15_Cc=39568, T5_L21_Cc="--")])
        self.assertEqual(out, {"098790": ["medical", "substance_use"]})

    def test_no_entry_marker_is_zero(self):
        out = services_from_rows(CODES, LABELS, [row("010040", T5_L15_Cc=991, T5_L23_Ca="-")])
        self.assertEqual(out, {"010040": ["medical"]})

    def test_unknown_marker_fails(self):
        with self.assertRaisesRegex(ValueError, "<16"):
            services_from_rows(CODES, LABELS, [row("X1", T5_L19_Cc="<16")])

    def test_substance_use_from_primary_care_addendum(self):
        # Medication for opioid use disorder given by a physician counts on line 21a, not line 21.
        out = services_from_rows(CODES, LABELS, [row("A1", T5_L15_Cc=10, T5_L21a_Cc=40)])
        self.assertEqual(out, {"A1": ["medical", "substance_use"]})

    def test_mental_health_from_primary_care_addendum(self):
        out = services_from_rows(CODES, LABELS, [row("A1", T5_L20a02_Cc=7)])
        self.assertEqual(out, {"A1": ["mental_health"]})

    def test_label_mismatch_fails(self):
        labels = list(LABELS)
        labels[CODES.index("T5_L19_Cc")] = "Total Vision Services (Lines 22a–c)-Patients (c)"
        with self.assertRaisesRegex(ValueError, "T5_L19_Cc"):
            services_from_rows(CODES, labels, [])

    def test_addendum_label_must_be_patients(self):
        labels = list(LABELS)
        labels[CODES.index("T5_L21a_Cc")] = "Physicians-FTEs (a)"
        with self.assertRaisesRegex(ValueError, "T5_L21a_Cc"):
            services_from_rows(CODES, labels, [])

    def test_missing_column_fails(self):
        i = CODES.index("T5_L22d_Cc")
        codes = CODES[:i] + CODES[i + 1:]
        labels = LABELS[:i] + LABELS[i + 1:]
        with self.assertRaisesRegex(ValueError, "T5_L22d_Cc"):
            services_from_rows(codes, labels, [])

    def test_skips_placeholder_rows(self):
        rows = [(None, None) + (1,) * len(COLS), ("---", "---") + ("---",) * len(COLS), row("A1", T5_L15_Cc=1)]
        self.assertEqual(list(services_from_rows(CODES, LABELS, rows)), ["A1"])

    def test_merge_prefers_reported(self):
        self.assertEqual(merge({"A": None}, {"A": ["dental"]}), {"A": ["dental"]})
        self.assertEqual(merge({"A": ["dental"]}, {"A": None}), {"A": ["dental"]})

    def test_year_mismatch_exits(self):
        with self.assertRaises(SystemExit):
            main(["H80-2025.xlsx", "LAL-2024.xlsx"])


if __name__ == "__main__":
    unittest.main()
