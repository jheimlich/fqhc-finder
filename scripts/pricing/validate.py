#!/usr/bin/env python3
"""
Validate sliding-fee records against pricing/schema.json rules (stdlib only, no jsonschema dependency).

  python3 scripts/pricing/validate.py              # checks pricing/data/ and pricing/drafts/
  python3 scripts/pricing/validate.py FILE...      # checks specific files

Exit code 1 if any record is invalid. Published records (pricing/data/) must be status=verified
with verified_by and verified_on set.
"""
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICES = {"medical", "dental", "behavioral", "vision", "pharmacy", "lab", "other"}
TOP_KEYS = {"oid", "organization", "status", "effective", "fpg_year", "source_url", "source_page", "retrieved",
            "extracted_by", "verified_by", "verified_on", "tiers", "fees", "notes",
            "source_sha256", "source_kind", "found_on", "revised", "revision_note",
            "review_method", "review_sample", "review_verify"}
SOURCE_KINDS = {"center_site", "hrsa_foia", "submission"}
VERIFIED_BY = re.compile(r"[A-Za-z0-9-]{1,39}|employee:[a-z0-9.-]+\.[a-z]{2,}")
FEE_KEYS = {"service", "item", "primary", "type", "types", "amounts", "unit", "note"}
FEE_TYPES = {"flat", "percent_discount", "cost_plus"}
REVIEW_METHODS = {"individual", "sample", "verify"}
REQUIRED = {"oid", "organization", "status", "effective", "fpg_year", "source_url", "retrieved", "tiers", "fees"}


def level_types(fee: dict) -> list:
    """The fee type at each income level: `types` when the row changes type across levels, else `type` everywhere."""
    types = fee.get("types")
    if isinstance(types, list):
        return types
    return [fee.get("type")] * len(fee.get("amounts") or [])


def main_type(types: list, amounts: list):
    """The row's `type` for a row with per-level `types`: the most common type among levels with a price
    (ties go to the lowest level), so readers that only know `type` still get the usual case."""
    levels = [t for t, a in zip(types, amounts) if a is not None] or list(types)
    if not levels:
        return None
    counts = Counter(levels)
    top = max(counts.values())
    return next(t for t in levels if counts[t] == top)


def is_date(s):
    try:
        date.fromisoformat(s)
        return True
    except (TypeError, ValueError):
        return False


def check(rec: dict, published: bool) -> list[str]:
    errs = []
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    missing = REQUIRED - rec.keys()
    if missing:
        errs.append(f"missing fields: {sorted(missing)}")
    extra = rec.keys() - TOP_KEYS
    if extra:
        errs.append(f"unknown fields: {sorted(extra)}")
    if not re.fullmatch(r"[0-9A-Z]{6,8}", str(rec.get("oid", ""))):
        errs.append("oid must be 6-8 characters, digits or capital letters")
    if rec.get("status") not in {"draft", "verified"}:
        errs.append("status must be 'draft' or 'verified'")
    for k in ("effective", "retrieved", "verified_on", "revised"):
        if k in rec and not is_date(rec[k]):
            errs.append(f"{k} must be YYYY-MM-DD")
    if not str(rec.get("source_url", "")).startswith(("http://", "https://")):
        errs.append("source_url must be an http(s) URL")
    if not isinstance(rec.get("fpg_year"), int) or rec.get("fpg_year", 0) < 2020:
        errs.append("fpg_year must be an integer >= 2020")
    if "source_sha256" in rec and not re.fullmatch(r"[0-9a-f]{64}", str(rec["source_sha256"])):
        errs.append("source_sha256 must be 64 lowercase hex characters")
    if "source_kind" in rec and rec["source_kind"] not in SOURCE_KINDS:
        errs.append(f"source_kind must be one of {sorted(SOURCE_KINDS)}")
    if "found_on" in rec and not str(rec["found_on"]).startswith(("http://", "https://")):
        errs.append("found_on must be an http(s) URL")
    if "review_method" in rec and rec["review_method"] not in REVIEW_METHODS:
        errs.append("review_method must be 'individual', 'sample' or 'verify'")
    if rec.get("review_method") == "sample" and not rec.get("review_sample"):
        errs.append("review_method 'sample' needs review_sample (the sample file it relied on)")
    if rec.get("review_method") == "verify" and not rec.get("review_verify"):
        errs.append("review_method 'verify' needs review_verify (the verify file it relied on)")
    if "verified_by" in rec and not VERIFIED_BY.fullmatch(str(rec["verified_by"])):
        errs.append("verified_by must be a GitHub username or employee:<domain>")

    tiers = rec.get("tiers")
    if not isinstance(tiers, list) or not tiers:
        errs.append("tiers must be a non-empty list")
        tiers = []
    last = 0
    for i, t in enumerate(tiers):
        where = f"tiers[{i}]"
        if not isinstance(t, dict):
            errs.append(f"{where} is not an object")
            continue
        if t.keys() - {"max_fpg", "label"}:
            errs.append(f"{where} unknown fields: {sorted(t.keys() - {'max_fpg', 'label'})}")
        m = t.get("max_fpg")
        if not isinstance(m, (int, float)) or m <= 0:
            errs.append(f"{where}.max_fpg must be a positive number")
        elif m <= last:
            errs.append(f"{where}.max_fpg must increase (got {m} after {last})")
        else:
            last = m
    if tiers and isinstance(tiers[0], dict) and isinstance(tiers[0].get("max_fpg"), (int, float)) \
            and tiers[0]["max_fpg"] < 100:
        errs.append("first tier must cover incomes up to at least 100% FPG (HRSA requirement)")

    fees = rec.get("fees")
    if not isinstance(fees, list) or not fees:
        errs.append("fees must be a non-empty list")
        fees = []
    primaries = Counter()
    for i, f in enumerate(fees):
        where = f"fees[{i}]"
        if not isinstance(f, dict):
            errs.append(f"{where} is not an object")
            continue
        extra = f.keys() - FEE_KEYS
        if extra:
            errs.append(f"{where} unknown fields: {sorted(extra)}")
        for k in ("service", "item", "type", "amounts"):
            if k not in f:
                errs.append(f"{where} missing {k}")
        if f.get("service") not in SERVICES:
            errs.append(f"{where}.service must be one of {sorted(SERVICES)}")
        if f.get("type") not in FEE_TYPES:
            errs.append(f"{where}.type must be one of {sorted(FEE_TYPES)}")
        if f.get("primary"):
            primaries[f.get("service")] += 1
        amts = f.get("amounts")
        if not isinstance(amts, list) or not amts:
            errs.append(f"{where}.amounts must be a non-empty list")
            continue
        if len(amts) != len(tiers):
            errs.append(f"{where}.amounts has {len(amts)} values but there are {len(tiers)} tiers")
        types = [f.get("type")] * len(amts)
        if "types" in f:
            t = f["types"]
            if not isinstance(t, list):
                errs.append(f"{where}.types must be a list with one fee type per tier")
            elif len(t) != len(amts):
                errs.append(f"{where}.types has {len(t)} values but amounts has {len(amts)}")
            else:
                bad = [j for j, x in enumerate(t) if x not in FEE_TYPES]
                for j in bad:
                    errs.append(f"{where}.types[{j}] must be one of {sorted(FEE_TYPES)}")
                if not bad:
                    types = t
                    want = main_type(t, amts)
                    if f.get("type") in FEE_TYPES and f.get("type") != want:
                        errs.append(f"{where}.type must be '{want}', the most common type in types")
        for j, a in enumerate(amts):
            if a is None:
                continue
            if not isinstance(a, (int, float)) or a < 0:
                errs.append(f"{where}.amounts[{j}] must be a number >= 0 or null")
            elif types[j] == "percent_discount" and a > 100:
                errs.append(f"{where}.amounts[{j}] is a percent and must be <= 100")
    for svc, n in primaries.items():
        if n > 1:
            errs.append(f"only one fee per service may be primary ({svc} has {n})")

    if published:
        if rec.get("status") != "verified":
            errs.append("records in pricing/data/ must have status 'verified'")
        if not rec.get("verified_by") or not rec.get("verified_on"):
            errs.append("records in pricing/data/ need verified_by and verified_on")
    return errs


def main(argv):
    if argv:
        files = [Path(a) for a in argv]
    else:
        files = sorted((ROOT / "pricing" / "data").glob("*.json")) + sorted((ROOT / "pricing" / "drafts").glob("*.json"))
    bad = 0
    for f in files:
        published = f.parent.name == "data"
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(f"✗ {f}: invalid JSON ({e})")
            bad += 1
            continue
        errs = check(rec, published)
        if errs or rec.get("oid") != f.stem:
            if rec.get("oid") != f.stem:
                errs.append(f"file name must be <oid>.json ({rec.get('oid')}.json)")
            bad += 1
            print(f"✗ {f.relative_to(ROOT) if f.is_relative_to(ROOT) else f}")
            for e in errs:
                print(f"    - {e}")
    print(f"{len(files) - bad}/{len(files)} records valid")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
