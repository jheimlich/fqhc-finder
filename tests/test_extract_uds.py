import unittest

from scripts.services.extract_uds import SERVICE_COLUMNS, main, merge, services_from_rows

CODES = ["BHCMISID", "GrantNumber"] + [c for _, c, _ in SERVICE_COLUMNS]
LABELS = [None, None,
          "Total Medical Care Services (Lines 8 + 10a– 14)-Patients (c)",
          "Total Dental Services (Lines 16–18)-Patients (c)",
          "Total Mental Health Services (Lines 20a-c)-Patients (c)",
          "Substance Use Disorder Services-Patients (c)",
          "Total Vision Services (Lines 22a–c)-Patients (c)",
          "Pharmacy Personnel (Lines 23a–d)-FTEs (a)"]


class ServicesFromRows(unittest.TestCase):
    def test_offered_when_positive(self):
        out = services_from_rows(CODES, LABELS, [("041960", "H80X", 120, 0, 5, "0", None, 1.5)])
        self.assertEqual(out, {"041960": ["medical", "mental_health", "pharmacy"]})

    def test_withheld_is_none(self):
        out = services_from_rows(CODES, LABELS, [("041960", "H80X") + ("---",) * 6])
        self.assertEqual(out, {"041960": None})

    def test_label_mismatch_fails(self):
        labels = list(LABELS)
        labels[3] = "Total Vision Services (Lines 22a–c)-Patients (c)"
        with self.assertRaisesRegex(ValueError, "T5_L19_Cc"):
            services_from_rows(CODES, labels, [])

    def test_missing_column_fails(self):
        i = CODES.index("T5_L22d_Cc")
        codes = CODES[:i] + CODES[i + 1:]
        labels = LABELS[:i] + LABELS[i + 1:]
        with self.assertRaisesRegex(ValueError, "T5_L22d_Cc"):
            services_from_rows(codes, labels, [])

    def test_skips_placeholder_rows(self):
        rows = [(None, None) + (1,) * 6, ("---", "---") + ("---",) * 6, ("A1", "H80") + (1,) * 6]
        self.assertEqual(list(services_from_rows(CODES, LABELS, rows)), ["A1"])

    def test_merge_prefers_reported(self):
        self.assertEqual(merge({"A": None}, {"A": ["dental"]}), {"A": ["dental"]})
        self.assertEqual(merge({"A": ["dental"]}, {"A": None}), {"A": ["dental"]})

    def test_year_mismatch_exits(self):
        with self.assertRaises(SystemExit):
            main(["H80-2025.xlsx", "LAL-2024.xlsx"])


if __name__ == "__main__":
    unittest.main()
