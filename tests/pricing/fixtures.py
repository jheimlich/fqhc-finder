"""Shared fixtures for pricing tests."""
import copy
import json

from tests.pricing._paths import ROOT

VERIFIED_046560 = json.loads((ROOT / "pricing" / "data" / "046560.json").read_text(encoding="utf-8"))
DOC_URL = VERIFIED_046560["source_url"]


def pass_output(record_overrides=None, review_overrides=None) -> dict:
    """A pass output shaped like EXTRACTION_SCHEMA, built from the verified Hardin County record."""
    rec = {k: copy.deepcopy(VERIFIED_046560[k]) for k in ("effective", "fpg_year", "source_page", "tiers", "fees", "notes")}
    rec.update(record_overrides or {})
    review = {"chosen_doc": DOC_URL, "effective_stated": True, "fpg_base_seen": 15960, "omitted": []}
    review.update(review_overrides or {})
    return {"record": rec, "review": review}
