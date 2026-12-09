import json
import unittest

from tests.pricing import _paths  # noqa: F401
from prompts import EXTRACTION_SCHEMA, build_prompt

ORG = {"oid": "046560", "organization": "HARDIN COUNTY REGIONAL HEALTH CENTER", "state": "TN"}
DOCS = [{"url": "https://a.org/new.pdf", "file": ".cache/pricing/docs/046560/a.pdf", "found_on": None},
        {"url": "https://a.org/old.pdf", "file": ".cache/pricing/docs/046560/b.pdf", "found_on": "https://a.org/billing"}]


class Prompts(unittest.TestCase):
    def test_prompts_differ_and_list_every_file(self):
        p1, p2 = build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)
        self.assertNotEqual(p1, p2)
        for d in DOCS:
            self.assertIn(d["file"], p1)
            self.assertIn(d["file"], p2)
            self.assertIn(d["url"], p1)
            self.assertIn(d["url"], p2)

    def test_prompts_carry_the_rules(self):
        for p in (build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)):
            self.assertIn("null", p)
            self.assertIn("primary", p)
            self.assertIn("most recent", p)

    def test_income_table_is_not_omitted_content(self):
        for p in (build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)):
            self.assertIn("income limits table", p)

    def test_multi_part_schedules_are_combined(self):
        for p in (build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)):
            self.assertIn("parts of one schedule", p)

    def test_mixed_rows_use_types(self):
        fee = EXTRACTION_SCHEMA["properties"]["record"]["properties"]["fees"]["items"]
        self.assertEqual(fee["properties"]["types"]["items"]["enum"], ["flat", "percent_discount", "cost_plus"])
        self.assertNotIn("types", fee["required"])
        for p in (build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)):
            self.assertIn("types", p)
            self.assertIn("one row", p)
            self.assertIn("instead of two rows", p)

    def test_neither_pass_mentions_the_other(self):
        for p in (build_prompt(1, ORG, DOCS), build_prompt(2, ORG, DOCS)):
            self.assertNotIn("pass 1", p.lower())
            self.assertNotIn("pass 2", p.lower())

    def test_schema_is_json_and_requires_record_and_review(self):
        json.dumps(EXTRACTION_SCHEMA)
        self.assertEqual(set(EXTRACTION_SCHEMA["required"]), {"record", "review"})
        self.assertEqual(set(EXTRACTION_SCHEMA["properties"]["review"]["required"]),
                         {"is_schedule", "chosen_doc", "effective_stated", "fpg_base_seen", "omitted"})


if __name__ == "__main__":
    unittest.main()


class IsSchedule(unittest.TestCase):
    def test_schema_requires_is_schedule(self):
        from prompts import EXTRACTION_SCHEMA, build_prompt
        rv = EXTRACTION_SCHEMA["properties"]["review"]
        self.assertIn("is_schedule", rv["required"])
        self.assertEqual(rv["properties"]["is_schedule"]["type"], "boolean")
        p = build_prompt(1, {"organization": "X", "state": "KY"}, [{"url": "u", "file": "f"}])
        self.assertIn("is_schedule", p)
        self.assertIn("application form", p)
