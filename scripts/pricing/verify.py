#!/usr/bin/env python3
"""
Verify a state's drafts after transcription: autofix, then one verifier-model check of every draft against its
cached source. Nothing is approved or published here; publish.py does that after a person says yes.

  python3 scripts/pricing/verify.py --state PA            # resumes: drafts already verified (unchanged) are skipped
  python3 scripts/pricing/verify.py --state PA --fresh    # verify every draft again

For each draft the verifier answers APPROVE, FIXED, REJECT, CONTACT, SCHEMA_GAP or NEEDS_HUMAN, applying the
owner's six standing rules (expired, stale, special-program scales, missing income ranges, partly clear schedules,
format gaps); R1 and R2 are also enforced in code. It may propose only four kinds of fix
(set_unit, null_cells, demote_primary, set_tier_max round-up within 1); it can never change one number into another.
A fix of any other kind, or one that doesn't fit the draft, sends the draft to a person with none of the model's
fixes applied. Results: pricing/reviews/<ST>-verify.json; notes: .cache/pricing/triage_<ST>/<oid>.md; every
decision left for a person: pricing/reviews/queue.md.

Runs on the Claude Code subscription. Exit 3 on the usage limit, 4 when it stops on network errors (sweep.sh
retries both); finished work is kept.
"""
import argparse
import copy
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from autofix import autofix  # noqa: E402
from backends import EXIT_NETWORK, BackendError, ClaudeCodeBackend, UsageLimitReached, is_network_error  # noqa: E402
from review import latest_report  # noqa: E402
from validate import check  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MODEL = "opus"
VERDICTS = ("APPROVE", "FIXED", "NEEDS_HUMAN", "REJECT", "CONTACT", "SCHEMA_GAP")
PUBLISHABLE = ("APPROVE", "FIXED")
STALE_YEARS = 3
DEFAULT_ASK = "your current sliding fee discount schedule, with the income (FPL) range and the price for each level"
OPS = ("set_unit", "null_cells", "demote_primary", "set_tier_max")
MAX_ERRORS_IN_A_ROW = 3
MAX_UNIT = 240

VERIFY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "reason", "fixes", "notes"],
    "properties": {
        "verdict": {"type": "string", "enum": list(VERDICTS)},
        "reason": {"type": "string"},
        "notes": {"type": "string"},
        "expires": {"type": "string", "description": "the schedule's own printed end/expiry date, YYYY-MM-DD, or ''"},
        "ask": {"type": "string", "description": "with CONTACT: what to ask the center for"},
        "fixes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["op"],
            "properties": {
                "op": {"type": "string", "enum": list(OPS)},
                "row": {"type": "integer"},
                "item_prefix": {"type": "string"},
                "tiers": {"type": "array", "items": {"type": "integer"}},
                "unit": {"type": "string"},
                "tier": {"type": "integer"},
                "value": {"type": "number"},
            }}},
    },
}

SYSTEM_PROMPT = ("You check transcribed health center sliding fee schedules against their source documents for a "
                 "human reviewer. Read the source with the Read tool, or pdftotext/pdftoppm through Bash. "
                 "Never guess a number. Answer only with the requested JSON.")

CHECKLIST = """\
Check this draft against the source, number by number. What the site shows patients: for each service, only the
first headline row (primary: true), as the service name, the amounts per income level and the `unit` text. The
`item` and notes are never shown. A blank (null) amount shows "ask the center".

Check:
1. Every tier bound. A last tier printed just under 200% means 200. A dollar limit one dollar under a round
   percentage of the poverty guideline means that round percentage.
2. Every fee amount, the service each row is filed under, and which rows are headlines. A headline reading
   "$0" or "100% off" misleads patients if the source shows a nominal fee there; then that level must be blank
   and the fee named in `unit`.
3. Printed conditions on a headline price (a minimum, "minimum due", "as low as", labs or supplies extra,
   "program patients only", new vs. established patient) must be in that row's `unit`.
4. "Nominal fee plus X% of the cost": a flat amount alone is wrong; levels whose dollar amount isn't printed
   must be blank, with the structure explained in `unit`.
5. Amounts that are out of order, or that two copies of the schedule print differently, must be blank.
6. The effective date and poverty-guideline year; whether the schedule has expired (a printed end date has
   passed); whether it is the health center's own general schedule (not a Title X, Ryan White or county
   program's scale, or a board packet).

Standing rules (the owner's decisions; apply them, don't ask):
R1. The schedule's own printed end or expiry date has passed -> REJECT ("expired; re-check next sweep").
    Always report a printed end date in `expires` (YYYY-MM-DD), else "".
R2. An old schedule with no printed end date: if its effective date or poverty-guideline year is within 3 years
    of today, it is fine (the site labels it "may be out of date"); older -> REJECT ("stale; re-check next sweep").
R3. A special program's scale rather than the center's general schedule (Title X family planning, Ryan White /
    HIV, a county indigent-care or financial-assistance program) -> REJECT.
R4. Prices but no income ranges for the levels, or no service named -> CONTACT, with `ask` saying exactly what to
    ask the center for (e.g. "the income (FPL) range for each level A-D").
R5. Only part of the schedule is clear -> publish the clear parts: blank the unclear cells (null_cells), explain
    in `unit` (set_unit), verdict FIXED. If nothing clear would remain -> CONTACT.
R6. Our format can't express it (e.g. a separate "No income" level cheaper than 0-100%) -> SCHEMA_GAP, saying
    what is missing in notes.

Answer:
- APPROVE: everything matches and nothing a patient sees would mislead them.
- FIXED: it is right once your fixes are applied.
- REJECT, CONTACT, SCHEMA_GAP: as the rules above say.
- NEEDS_HUMAN: only when none of the rules settles it (e.g. amounts you can't read at all, or a fix that needs
  anything beyond the four kinds below).

Fixes: you may never change a number into a different number, never add a row and never invent a price. Only:
- {"op": "set_unit", "row": i, "item_prefix": "<first words of fees[i].item>", "unit": "<short text>"}
- {"op": "null_cells", "row": i, "item_prefix": "...", "tiers": [level indexes from 0]}
- {"op": "demote_primary", "row": i, "item_prefix": "..."}
- {"op": "set_tier_max", "tier": i, "value": <bound>}  (only to round a bound up by at most 1, e.g. 149 -> 150)
If the draft needs anything else, answer NEEDS_HUMAN and say what in notes.
`reason`: at most 25 words, for the reviewer. `notes`: what you checked and anything the reviewer should know.
"""


def _sha(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _dirs(root: Path) -> dict:
    p = root / "pricing"
    return {"drafts": p / "drafts", "data": p / "data", "reviews": p / "reviews", "rejected": p / "rejected"}


def verify_path(root: Path, st: str) -> Path:
    return _dirs(root)["reviews"] / f"{st}-verify.json"


def _row(d: dict, fix: dict) -> dict:
    fees = d.get("fees") or []
    i = fix.get("row")
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(fees):
        raise ValueError(f"row {i!r} does not exist")
    prefix = (fix.get("item_prefix") or "").strip()
    if not prefix or not str(fees[i].get("item", "")).startswith(prefix):
        raise ValueError(f"row {i} is {fees[i].get('item', '')!r}, not {prefix!r}")
    return fees[i]


def apply_fixes(draft: dict, fixes: list) -> tuple:
    """Apply the verifier's fixes, all or nothing. Returns (draft, applied descriptions, errors)."""
    d = copy.deepcopy(draft)
    applied = []
    try:
        for fix in fixes:
            op = fix.get("op") if isinstance(fix, dict) else None
            if op == "set_unit":
                f = _row(d, fix)
                unit = fix.get("unit")
                if not isinstance(unit, str) or not unit.strip() or len(unit) > MAX_UNIT:
                    raise ValueError("set_unit needs a short, non-empty unit")
                f["unit"] = unit.strip()
                applied.append(f"fees[{fix['row']}] {f['item'][:40]}: unit \"{f['unit']}\"")
            elif op == "null_cells":
                f = _row(d, fix)
                idx = fix.get("tiers")
                n = len(f.get("amounts") or [])
                if not isinstance(idx, list) or not idx or any(
                        not isinstance(j, int) or isinstance(j, bool) or not 0 <= j < n for j in idx):
                    raise ValueError(f"null_cells levels {idx!r} out of range")
                printed = [f["amounts"][j] for j in idx]
                for j in idx:
                    f["amounts"][j] = None
                applied.append(f"fees[{fix['row']}] {f['item'][:40]}: blanked levels "
                               f"{', '.join(str(j + 1) for j in idx)} (printed {printed})")
            elif op == "demote_primary":
                f = _row(d, fix)
                if not f.get("primary"):
                    raise ValueError(f"fees[{fix['row']}] is not a headline")
                f.pop("primary")
                applied.append(f"fees[{fix['row']}] {f['item'][:40]}: no longer a headline")
            elif op == "set_tier_max":
                tiers = d.get("tiers") or []
                i, v = fix.get("tier"), fix.get("value")
                if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(tiers):
                    raise ValueError(f"tier {i!r} does not exist")
                old = tiers[i].get("max_fpg")
                if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 < v - old <= 1:
                    raise ValueError(f"tier {i} bound {old} -> {v} is not a round-up within 1")
                if i + 1 < len(tiers) and v >= tiers[i + 1].get("max_fpg", float("inf")):
                    raise ValueError(f"tier {i} bound {v} would reach the next tier")
                tiers[i]["max_fpg"] = int(v) if float(v).is_integer() else v
                applied.append(f"tier {i + 1} upper bound {old:g}% -> {v:g}%")
            else:
                raise ValueError(f"fix {op!r} is not allowed")
    except ValueError as e:
        return copy.deepcopy(draft), [], [str(e)]
    return d, applied, []


def _has_price(rec: dict) -> bool:
    return any(a is not None for f in rec.get("fees") or [] for a in f.get("amounts") or [])


def _standing_rules(verdict: str, rec: dict, expires: str, today: date) -> tuple:
    """R1 (printed end date passed) and R2 (older than 3 years), checked in code whatever the model said."""
    if verdict in ("REJECT", "SCHEMA_GAP"):
        return verdict, None
    try:
        end = date.fromisoformat(expires) if expires else None
    except ValueError:
        end = None
    if end and end < today:
        return "REJECT", f"Printed end date {end.isoformat()} has passed: expired; re-check next sweep."
    cutoff = date(today.year - STALE_YEARS, today.month, min(today.day, 28))
    try:
        eff = date.fromisoformat(str(rec.get("effective")))
    except ValueError:
        eff = None
    fpg = rec.get("fpg_year") if isinstance(rec.get("fpg_year"), int) else None
    recent = (eff is not None and eff >= cutoff) or (fpg is not None and fpg >= today.year - STALE_YEARS)
    if not recent and (eff is not None or fpg is not None):
        return "REJECT", (f"Effective {rec.get('effective')}, {rec.get('fpg_year')} poverty guidelines: older than "
                          f"{STALE_YEARS} years: stale; re-check next sweep.")
    tops = [t.get("max_fpg") for t in rec.get("tiers", []) if isinstance(t.get("max_fpg"), (int, float))]
    if verdict in ("APPROVE", "FIXED") and tops and max(tops) < 200:
        return "CONTACT", (f"Levels printed only up to {max(tops)}% FPG; the site would show full charge below 200%. "
                           "Ask the center for the rest.")
    return verdict, None


def _sources(root: Path, oid: str) -> list:
    p = root / ".cache" / "pricing" / "candidates" / f"{oid}.json"
    if not p.exists():
        return []
    docs = json.loads(p.read_text(encoding="utf-8")).get("docs", [])
    return [{"url": d["url"], "file": str(root / d["file"])} for d in docs
            if d.get("file") and (root / d["file"]).exists()]


def build_prompt(rec: dict, concerns: list, sources: list, scratch: Path) -> str:
    rows = "\n".join(f"  fees[{i}]: {f.get('service')} | {json.dumps(f.get('item'), ensure_ascii=False)}"
                     f"{' | headline' if f.get('primary') else ''}" for i, f in enumerate(rec.get("fees") or []))
    tiers = ", ".join(f"[{i}] <= {t.get('max_fpg')}%" for i, t in enumerate(rec.get("tiers") or []))
    srcs = "\n".join(f"  - {s['file']}{'  (the source this draft names)' if s['url'] == rec.get('source_url') else ''}"
                     f"\n    from {s['url']}" for s in sources)
    cons = "\n".join(f"  - {c.get('code')}: {c.get('message')}" for c in concerns) or "  (none)"
    return (f"Organization: {rec.get('organization')} (oid {rec.get('oid')})\n\n"
            f"Cached source files (read them; save any page images under {scratch}):\n{srcs}\n\n"
            f"Concerns flagged by the transcription checks:\n{cons}\n\n"
            f"Income levels: {tiers}\nRows:\n{rows}\n\n"
            f"Draft JSON:\n{json.dumps(rec, indent=1, ensure_ascii=False)}\n\n{CHECKLIST}")


def _note(path: Path, r: dict) -> None:
    lines = [f"Recommendation: {r['verdict']}", "", f"Reason: {r['reason']}", ""]
    if r["autofixes"]:
        lines += ["Autofix:"] + [f"- {x}" for x in r["autofixes"]] + [""]
    if r["fixes"]:
        lines += ["Verifier fixes applied:"] + [f"- {x}" for x in r["fixes"]] + [""]
    if r.get("rejected_fixes"):
        lines += ["Verifier fixes NOT applied:"] + [f"- {x}" for x in r["rejected_fixes"]] + [""]
    if r.get("notes"):
        lines += ["Notes:", r["notes"], ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def verify_org(root: Path, st: str, res: dict, agent, today: date) -> dict:
    oid = res["oid"]
    dpath = _dirs(root)["drafts"] / f"{oid}.json"
    note = root / ".cache" / "pricing" / f"triage_{st}" / f"{oid}.md"
    base = {"oid": oid, "organization": res.get("organization", ""), "autofixes": [], "fixes": [], "notes": "",
            "triage": str(note.relative_to(root)), "cost_usd": 0.0, "checked": today.isoformat()}
    if not dpath.exists():
        r = {**base, "verdict": "NEEDS_HUMAN", "draft_sha": None,
             "reason": "No draft: the transcription failed its checks; a person must transcribe it.",
             "notes": "; ".join(c.get("message", "") for c in res.get("concerns", []))}
        _note(note, r)
        return r
    original = json.loads(dpath.read_text(encoding="utf-8"))
    rec, autofixes = autofix(original)
    sources = _sources(root, oid)
    if not sources:
        r = {**base, "verdict": "NEEDS_HUMAN", "autofixes": autofixes,
             "reason": "No cached copy of the source document to check against."}
    else:
        scratch = root / ".cache" / "pricing" / f"triage_{st}" / "pages"
        out = agent(build_prompt(rec, res.get("concerns", []), sources, scratch), VERIFY_SCHEMA)
        ans = out["output"]
        verdict = ans.get("verdict") if ans.get("verdict") in VERDICTS else "NEEDS_HUMAN"
        r = {**base, "autofixes": autofixes, "reason": str(ans.get("reason", ""))[:300],
             "notes": str(ans.get("notes", "")), "cost_usd": round(float(out.get("cost_usd") or 0), 4)}
        fixes = ans.get("fixes") or []
        r["ask"] = str(ans.get("ask") or "").strip()
        if verdict in PUBLISHABLE:
            fixed, applied, errors = apply_fixes(rec, fixes)
            if not errors:
                errors = check(fixed, published=False)
            if errors:
                verdict = "NEEDS_HUMAN"
                r["reason"] = "A proposed fix could not be applied safely: " + "; ".join(errors)[:200]
                r["rejected_fixes"] = [json.dumps(f, ensure_ascii=False) for f in fixes]
            elif not _has_price(fixed):
                verdict = "CONTACT"  # R5: nothing clear would remain
                r["reason"] = "Nothing on the schedule is clear enough to publish."
                r["rejected_fixes"] = [json.dumps(f, ensure_ascii=False) for f in fixes]
            else:
                rec = fixed
                r["fixes"] = applied
                verdict = "FIXED" if (applied or autofixes) else "APPROVE"
        elif fixes:
            r["rejected_fixes"] = [json.dumps(f, ensure_ascii=False) for f in fixes]
        verdict, why = _standing_rules(verdict, rec, str(ans.get("expires") or ""), today)
        if why:
            r["reason"] = why
        if verdict == "CONTACT" and not r["ask"]:
            r["ask"] = DEFAULT_ASK
        r["verdict"] = verdict
    if rec != original and not check(rec, published=False):
        dpath.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    r["draft_sha"] = _sha(rec)
    _note(note, r)
    return r


def _load(root: Path, st: str, today: date) -> dict:
    path = verify_path(root, st)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"state": st, "date": today.isoformat(), "model": MODEL, "report": None, "published": None, "results": {}}


def _save(root: Path, st: str, out: dict) -> Path:
    path = verify_path(root, st)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _done(root: Path, prev: dict) -> bool:
    """A recorded result still holds: not an error, and its draft is unchanged (or gone: published or rejected)."""
    if not prev or prev.get("verdict") not in VERDICTS:
        return False
    dpath = _dirs(root)["drafts"] / f"{prev['oid']}.json"
    if not dpath.exists():
        return True  # published or rejected since: nothing left to verify
    return prev.get("draft_sha") == _sha(json.loads(dpath.read_text(encoding="utf-8")))


def verify_state(root: Path, st: str, agent, today: date, fresh: bool = False) -> int:
    rep_path = latest_report(root, st)
    report = json.loads(rep_path.read_text(encoding="utf-8"))
    todo = [r for r in report["results"] if r.get("draft_path") or r.get("status") == "concerns"]
    # Without a draft, an org already published or rejected (e.g. reviewed by hand before this step) is settled.
    d = _dirs(root)
    todo = [r for r in todo if (d["drafts"] / f"{r['oid']}.json").exists()
            or not ((d["data"] / f"{r['oid']}.json").exists() or (d["rejected"] / f"{r['oid']}.json").exists())]
    out = _load(root, st, today)
    if fresh:
        out["results"] = {}
    out.update(report=str(rep_path.relative_to(root)), model=MODEL, published=out.get("published"))
    out["date"] = today.isoformat()
    code, errors_in_a_row = 0, 0
    for res in todo:
        oid = res["oid"]
        if not fresh and _done(root, out["results"].get(oid)):
            continue
        try:
            r = verify_org(root, st, res, agent, today)
            errors_in_a_row = 0
        except UsageLimitReached:
            print("Stopped: Claude usage limit reached. Re-run the same command after the reset; finished work is kept.")
            code = 3
            break
        except BackendError as e:
            errors_in_a_row += 1
            if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
                print(f"Stopped: {MAX_ERRORS_IN_A_ROW} organizations in a row failed (last: {e}). "
                      "Re-run the same command; finished work is kept.")
                code = EXIT_NETWORK if is_network_error(e) else 3
                # drop the errors recorded in this streak so they are retried, then stop
                for o in [k for k, v in out["results"].items() if v.get("verdict") == "ERROR"]:
                    out["results"].pop(o)
                break
            r = {"oid": oid, "organization": res.get("organization", ""), "verdict": "ERROR",
                 "reason": str(e)[:200], "autofixes": [], "fixes": [], "notes": "", "checked": today.isoformat()}
        out["results"][oid] = r
        print(f"{oid:<9} {r['verdict']:<12} {r['reason'][:70]}", flush=True)
        _save(root, st, out)
    out["published"] = None if any(v.get("verdict") in PUBLISHABLE and
                                   (_dirs(root)["drafts"] / f"{k}.json").exists()
                                   for k, v in out["results"].items()) else out.get("published")
    _save(root, st, out)
    write_queue(root)
    return code


def write_queue(root: Path) -> Path:
    """Every draft a person (or the center) must settle, across states, grouped by what has to happen next.
    Items drop out once the draft is published (pricing/data) or rejected (pricing/rejected)."""
    d = _dirs(root)
    items = []
    for vf in sorted(d["reviews"].glob("*-verify.json")):
        v = json.loads(vf.read_text(encoding="utf-8"))
        for oid, r in sorted(v.get("results", {}).items()):
            if r.get("verdict") in PUBLISHABLE or r.get("verdict") not in VERDICTS:
                continue
            if (d["data"] / f"{oid}.json").exists() or (d["rejected"] / f"{oid}.json").exists():
                continue
            items.append((r["verdict"], v["state"], oid, r))

    def cell(x):
        return str(x or "").replace("|", "/").replace("\n", " ")

    lines = ["# Pricing decisions waiting outside the daily batch", "",
             "Written by verify.py; publish.py never approves these. Decide with "
             "`review.py <oid> --approve --by <you>` or `review.py --reject <oid> --why \"...\"`; "
             "`outreach.py --month` drafts the emails for the first section.", ""]
    sections = (("CONTACT", "Contact the center", "| State | OID | Organization | Ask for | Note |",
                 lambda r: f"{cell(r.get('ask') or DEFAULT_ASK)}"),
                ("SCHEMA_GAP", "Schema gaps", "| State | OID | Organization | What the format can't hold | Note |",
                 lambda r: cell(r.get("reason"))),
                ("NEEDS_HUMAN", "Needs human", "| State | OID | Organization | Why | Note |",
                 lambda r: cell(r.get("reason"))),
                ("REJECT", "Rejected", "| State | OID | Organization | Why (re-check next sweep) | Note |",
                 lambda r: cell(r.get("reason"))))
    for verdict, title, head, col in sections:
        rows = [x for x in items if x[0] == verdict]
        lines += [f"## {title} ({len(rows)})", ""]
        if rows:
            lines += [head, "|---|---|---|---|---|"]
            for _, st, oid, r in rows:
                lines.append(f"| {st} | {oid} | {cell(r.get('organization'))} | {col(r)} | `{r.get('triage', '')}` |")
        if verdict == "REJECT":
            lines.append("Rejected schedules are re-checked on the next sweep: a newer schedule replaces them.")
        lines.append("")
    path = d["reviews"] / "queue.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def default_agent():
    backend = ClaudeCodeBackend(model=MODEL, tools=("Read", "Bash"), system_prompt=SYSTEM_PROMPT,
                                allowed=("Read", "Bash(pdftotext:*)", "Bash(pdftoppm:*)"))
    return backend.run


def main(argv=None, agent=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--state", required=True)
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args(argv)
    return verify_state(ROOT, a.state.upper(), agent or default_agent(), date.today(), fresh=a.fresh)


if __name__ == "__main__":
    sys.exit(main())
