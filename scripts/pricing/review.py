#!/usr/bin/env python3
"""
Human review of draft fee schedules. Nothing reaches the public site without this step.

  python3 scripts/pricing/review.py                         # list drafts waiting for review
  python3 scripts/pricing/review.py 0417140                 # show a draft as a table, to compare with the source PDF
  python3 scripts/pricing/review.py 0417140 --approve --by your-github-name
                                                            # mark verified and move to pricing/data/ (published on next build)
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRAFTS = ROOT / "pricing" / "drafts"
DATA = ROOT / "pricing" / "data"
sys.path.insert(0, str(Path(__file__).parent))
from validate import check, level_types  # noqa: E402


def money(fee_type, a):
    if a is None:
        return "N/A"
    if fee_type == "percent_discount":
        return f"{a:g}% off"
    if fee_type == "cost_plus":
        return f"cost+${a:,.2f}"
    return f"${a:,.0f}" if float(a).is_integer() else f"${a:,.2f}"


def show(rec):
    print(f"\n{rec['organization']}  (oid {rec['oid']})")
    print(f"Source:    {rec['source_url']}" + (f"  (page {rec['source_page']})" if rec.get("source_page") else ""))
    print(f"Effective: {rec['effective']}   FPG year: {rec['fpg_year']}   Extracted by: {rec.get('extracted_by', '?')}\n")
    heads = [f"≤{t['max_fpg']:g}%" + (f" {t['label']}" if t.get("label") else "") for t in rec["tiers"]]
    w0 = min(48, max(len(f"{f['service']}: {f['item']}") for f in rec["fees"]) + 2)
    widths = [max(12, len(h) + 2) for h in heads]
    print("".ljust(w0) + "".join(h.rjust(w) for h, w in zip(heads, widths)))
    print("-" * (w0 + sum(widths)))
    for f in rec["fees"]:
        label = f"{'★ ' if f.get('primary') else ''}{f['service']}: {f['item']}"
        cells = [money(t, a) for t, a in zip(level_types(f), f["amounts"])]
        print(label[:w0 - 1].ljust(w0) + "".join(c.rjust(w) for c, w in zip(cells, widths)))
        if f.get("note") or f.get("unit"):
            print("    " + " · ".join(x for x in (f.get("unit"), f.get("note")) if x))
    print(f"\nAbove {rec['tiers'][-1]['max_fpg']:g}% FPG: full charge.")
    if rec.get("notes"):
        print(f"Notes: {rec['notes']}")
    print("\n★ = headline price shown on the site for that service.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("oid", nargs="?")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--by", help="your GitHub username (required with --approve)")
    a = ap.parse_args()

    if not a.oid:
        drafts = sorted(DRAFTS.glob("*.json"))
        print(f"{len(drafts)} draft(s) waiting for review:")
        for f in drafts:
            r = json.loads(f.read_text(encoding="utf-8"))
            print(f"  {r['oid']:<9} {r['organization'][:60]}  ({r['effective']})")
        return 0

    path = DRAFTS / f"{a.oid}.json"
    if not path.exists():
        sys.exit(f"No draft {path.relative_to(ROOT)}")
    rec = json.loads(path.read_text(encoding="utf-8"))
    show(rec)
    if not a.approve:
        print("\nCheck every number against the source. If all match:\n"
              f"  python3 scripts/pricing/review.py {a.oid} --approve --by <your-github-name>")
        return 0
    if not a.by:
        sys.exit("--approve needs --by <your-github-name>")

    rec.update(status="verified", verified_by=a.by, verified_on=date.today().isoformat())
    errs = check(rec, published=True)
    if errs:
        sys.exit("Cannot approve; fix these first:\n  - " + "\n  - ".join(errs))
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / f"{a.oid}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    path.unlink()
    print(f"\n✓ Approved. Moved to pricing/data/{a.oid}.json. Commit and push to publish.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
