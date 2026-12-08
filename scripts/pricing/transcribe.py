#!/usr/bin/env python3
"""
Transcribe sliding fee schedules found by discover.py: two independent passes, comparison, rule checks,
drafts in pricing/drafts/, and a batch report in pricing/reports/.

  python3 scripts/pricing/transcribe.py --state TN        # one state
  python3 scripts/pricing/transcribe.py --oid 046560      # one organization
  python3 scripts/pricing/transcribe.py --state TN --fresh   # ignore saved passes and redo them

Runs on the Claude Code subscription (`claude -p`). If the usage limit is reached it stops, keeps finished
work, and exits 3: run the same command again after the reset. Nothing here publishes anything.
"""
import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backends import BackendError, UsageLimitReached, get_backend  # noqa: E402
from build_data import title_case  # noqa: E402
from compare import compare_passes  # noqa: E402
from concerns import Concern  # noqa: E402
from prompts import EXTRACTION_SCHEMA, build_prompt  # noqa: E402
from report import write_report  # noqa: E402
from rules import rule_checks  # noqa: E402
from validate import check  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]  # tests point this at a temporary tree
MODEL = "opus"


def docs_for(cand: dict) -> list[dict]:
    via = {c["url"]: c.get("via") for c in cand.get("candidates", [])}
    out = []
    for d in cand.get("docs", []):
        v = via.get(d["url"])
        out.append({"url": d["url"], "file": d["file"], "found_on": v if str(v).startswith(("http://", "https://")) else None})
    return out


def _shape_ok(p: dict) -> bool:
    rec = p.get("record") if isinstance(p, dict) else None
    return (isinstance(rec, dict) and isinstance(p.get("review"), dict)
            and isinstance(rec.get("tiers"), list) and all(isinstance(t, dict) for t in rec["tiers"])
            and isinstance(rec.get("fees"), list) and all(isinstance(f, dict) for f in rec["fees"]))


def _run_pass(n: int, cand: dict, docs: list, backend, run_dir: Path, fresh: bool) -> dict:
    path = run_dir / f"{cand['oid']}.pass{n}.json"
    if path.exists() and not fresh:
        return json.loads(path.read_text(encoding="utf-8"))
    res = backend.run(build_prompt(n, cand, docs), EXTRACTION_SCHEMA)
    path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return res


def _result(cand, status, concerns=(), draft_path=None, cost=0.0, headline=None) -> dict:
    return {"oid": cand["oid"], "organization": title_case(cand.get("organization", "")), "status": status,
            "concerns": list(concerns), "draft_path": draft_path, "cost_usd": round(cost, 4), "headline": headline or {}}


def process_org(cand: dict, backend, run_dir: Path, today: date, fresh: bool = False) -> dict:
    oid = cand["oid"]
    docs = docs_for(cand)
    if not docs:
        return _result(cand, "no_document")
    try:
        p1 = _run_pass(1, cand, docs, backend, run_dir, fresh)
        p2 = _run_pass(2, cand, docs, backend, run_dir, fresh)
    except UsageLimitReached:
        raise
    except BackendError as e:
        return _result(cand, "error", [Concern(oid, "error", str(e))])
    cost = p1.get("cost_usd", 0) + p2.get("cost_usd", 0)
    a, b = p1.get("output"), p2.get("output")
    if not (_shape_ok(a) and _shape_ok(b)):
        return _result(cand, "concerns", [Concern(oid, "invalid_record", "A transcription came back in the wrong shape.")],
                       cost=cost)

    concerns = compare_passes(oid, a, b)
    chosen = a["review"].get("chosen_doc")
    doc = next((d for d in docs if d["url"] == chosen), None)
    if doc is None:
        return _result(cand, "concerns", concerns + [Concern(oid, "unknown_source",
                       "The transcription named a document that wasn't in the list.", values=[chosen])], cost=cost)
    draft = {**a["record"], "oid": oid, "organization": title_case(cand.get("organization", "")), "status": "draft",
             "source_url": chosen, "retrieved": today.isoformat(), "extracted_by": f"claude-code:{MODEL} x2",
             "source_kind": "center_site",
             "source_sha256": hashlib.sha256((ROOT / doc["file"]).read_bytes()).hexdigest()}
    if doc["found_on"]:
        draft["found_on"] = doc["found_on"]
    fpg = json.loads((ROOT / "pricing" / "fpg.json").read_text(encoding="utf-8"))
    ctx = {"state": cand.get("state"), "websites": cand.get("websites", []), "found_on": doc["found_on"],
           "source_kind": "center_site", "today": today, "fpg": fpg}
    concerns += rule_checks(oid, draft, a["review"], ctx)
    headline = {f["service"]: f["amounts"] for f in draft["fees"] if f.get("primary")}

    published = ROOT / "pricing" / "data" / f"{oid}.json"
    if published.exists():
        pub = json.loads(published.read_text(encoding="utf-8"))
        diff = compare_passes(oid, {"record": draft, "review": {"chosen_doc": None}},
                              {"record": pub, "review": {"chosen_doc": None}})
        if not diff:
            return _result(cand, "unchanged", cost=cost, headline=headline)
        concerns.append(Concern(oid, "changes_published", "Differs from the published schedule: "
                                + "; ".join(f"{c.code} {c.row or ''}".strip() for c in diff)))

    draft_path = None
    if not check(draft, published=False):
        path = ROOT / "pricing" / "drafts" / f"{oid}.json"
        path.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        draft_path = str(path.relative_to(ROOT))
    return _result(cand, "concerns" if concerns else "clean", concerns, draft_path, cost, headline)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--state")
    g.add_argument("--oid")
    ap.add_argument("--backend", default="claude-code")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--fresh", action="store_true")
    a = ap.parse_args(argv)

    cand_dir = ROOT / ".cache" / "pricing" / "candidates"
    if a.oid:
        scope, files = a.oid, [cand_dir / f"{a.oid}.json"]
        if not files[0].exists():
            sys.exit(f"No candidates for {a.oid}; run discover.py --oid {a.oid} first.")
    else:
        scope = a.state.upper()
        files = [f for f in sorted(cand_dir.glob("*.json"))
                 if json.loads(f.read_text(encoding="utf-8")).get("state") == scope]
        if not files:
            sys.exit(f"No candidates for {scope}; run discover.py --state {scope} first.")
    backend = get_backend(a.backend, a.model)
    run_dir = ROOT / ".cache" / "pricing" / "runs" / scope
    run_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    results, code = [], 0
    for f in files:
        cand = json.loads(f.read_text(encoding="utf-8"))
        try:
            r = process_org(cand, backend, run_dir, today, a.fresh)
        except UsageLimitReached:
            print("Stopped: Claude usage limit reached. Re-run the same command after the reset; finished work is kept.")
            code = 3
            break
        results.append(r)
        print(f"{r['oid']:<9} {r['status']:<12} {r['organization'][:50]}")
    md, _ = write_report(scope, results, ROOT / "pricing" / "reports", today)
    print(f"Report: {md.relative_to(ROOT)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
