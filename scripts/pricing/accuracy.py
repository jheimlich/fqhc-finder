#!/usr/bin/env python3
"""
Accuracy gate: can the pipeline reproduce the human-verified schedules, and do its two passes agree?

  python3 scripts/pricing/accuracy.py --report pricing/reports/2026-12-08-TN.json

Re-transcribes every record in pricing/data/ from its source (fresh, on the Claude Code subscription), compares
it with the verified record, then reads the batch report for the pass-agreement rate. Exit 0 = PASS.
PASS needs every verified record reproduced and >= 80% of documents with full agreement between passes.
"""
import argparse
import hashlib
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backends import UsageLimitReached, get_backend  # noqa: E402
from compare import compare_to_verified  # noqa: E402
import transcribe  # noqa: E402

AGREEMENT_BAR = 0.80
PASS_CODES = {"source_mismatch", "tier_mismatch", "row_missing", "amount_mismatch", "type_mismatch", "primary_mismatch"}
WITH_DOCUMENT = {"clean", "concerns", "unchanged"}


def gate(verified_results: list[tuple[str, list[str], list[str]]], report: dict) -> dict:
    docs = [r for r in report.get("results", []) if r["status"] in WITH_DOCUMENT]
    agree = [r for r in docs if not ({c["code"] for c in r.get("concerns", [])} & PASS_CODES)]
    rate = len(agree) / len(docs) if docs else 0.0
    verified_ok = bool(verified_results) and all(not failures for _, failures, _ in verified_results)
    cost = sum(r.get("cost_usd", 0) for r in docs)
    return {"verified_ok": verified_ok, "agreement_rate": round(rate, 3), "docs": len(docs),
            "cost_per_doc": cost / len(docs) if docs else 0.0, "pass": verified_ok and rate >= AGREEMENT_BAR}


def _docs_for_record(rec: dict) -> tuple[dict, list[dict]]:
    """Use the discover.py candidates when present; otherwise download the verified source."""
    root = transcribe.ROOT
    cand_path = root / ".cache" / "pricing" / "candidates" / f"{rec['oid']}.json"
    if cand_path.exists():
        cand = json.loads(cand_path.read_text(encoding="utf-8"))
        if transcribe.docs_for(cand):
            return cand, transcribe.docs_for(cand)
    from discover import Site  # network only when needed
    p = urllib.parse.urlparse(rec["source_url"])
    _, _, data = Site(f"{p.scheme}://{p.netloc}").get(rec["source_url"], max_bytes=15 * 1024 * 1024)
    out = root / ".cache" / "pricing" / "docs" / rec["oid"]
    out.mkdir(parents=True, exist_ok=True)
    f = out / (hashlib.sha1(rec["source_url"].encode()).hexdigest()[:10] + ".pdf")
    f.write_bytes(data)
    cand = {"oid": rec["oid"], "organization": rec["organization"], "state": ""}
    return cand, [{"url": rec["source_url"], "file": str(f.relative_to(root)), "found_on": rec.get("found_on")}]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pricing accuracy gate")
    ap.add_argument("--report", required=True, type=Path)
    ap.add_argument("--model", default=transcribe.MODEL)
    a = ap.parse_args(argv)
    report = json.loads(a.report.read_text(encoding="utf-8"))
    backend = get_backend("claude-code", a.model)
    run_dir = transcribe.ROOT / ".cache" / "pricing" / "runs" / "accuracy"
    run_dir.mkdir(parents=True, exist_ok=True)
    verified_results = []
    for f in sorted((transcribe.ROOT / "pricing" / "data").glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        cand, docs = _docs_for_record(rec)
        try:
            p1 = transcribe._run_pass(1, cand, docs, backend, run_dir, fresh=False)
        except UsageLimitReached:
            print("Stopped: Claude usage limit reached. Re-run after the reset; finished work is kept.")
            return 3
        failures, notes = compare_to_verified(p1["output"]["record"], rec)
        verified_results.append((rec["oid"], failures, notes))
        print(f"{rec['oid']}: {'reproduced' if not failures else 'NOT reproduced'}")
        for x in failures:
            print(f"    failure: {x}")
        for x in notes:
            print(f"    note: {x}")
    g = gate(verified_results, report)
    print(f"\nVerified records reproduced: {g['verified_ok']}")
    print(f"Pass agreement: {g['agreement_rate']:.0%} of {g['docs']} documents (bar {AGREEMENT_BAR:.0%})")
    print(f"Model cost per document (both passes, equivalent): ${g['cost_per_doc']:.2f}")
    print("PASS" if g["pass"] else "FAIL")
    return 0 if g["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
