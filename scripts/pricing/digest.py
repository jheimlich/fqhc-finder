#!/usr/bin/env python3
"""
The daily summary a person reads before saying yes to publish.py.

  python3 scripts/pricing/digest.py

Per verified, unpublished state: how many drafts are ready (APPROVE/FIXED), the fixes applied to them, and the
new items waiting outside the batch (contact the center, schema gaps, needs a person, rejected).
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify  # noqa: E402
from publish import plan  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reports  # noqa: E402  visitor reports from the center-page forms (D1)

ROOT = Path(__file__).resolve().parents[2]
LABELS = {"CONTACT": "contact the center", "SCHEMA_GAP": "schema gap", "NEEDS_HUMAN": "needs a person",
          "REJECT": "rejected", "ERROR": "error (verify.py --state again)"}


def main(argv=None, root=ROOT, report_lines=None) -> int:
    steps = {s["state"]: s for s in plan(root)}
    total = sum(len(s["approve"]) for s in steps.values())
    print(f"Pricing digest: ready to publish: {total}")
    for vf in sorted((root / "pricing" / "reviews").glob("*-verify.json")):
        v = json.loads(vf.read_text(encoding="utf-8"))
        if v.get("published"):
            continue
        st, res = v["state"], v.get("results", {})
        counts = Counter(r.get("verdict") for r in res.values())
        ready = steps.get(st, {}).get("approve", [])
        rest = ", ".join(f"{counts[k]} {LABELS[k]}" for k in LABELS if counts.get(k))
        print(f"\n{st}: {len(ready)} ready ({counts.get('APPROVE', 0)} clean, {counts.get('FIXED', 0)} fixed)"
              + (f"; {rest}" if rest else ""))
        for oid in ready:
            r = res[oid]
            for fx in r.get("autofixes", []) + r.get("fixes", []):
                print(f"  fix {oid}: {fx}")
        for oid, why in steps.get(st, {}).get("held", []):
            print(f"  held {oid}: {why}")
        for oid, r in sorted(res.items()):
            if r.get("verdict") in LABELS:
                extra = r.get("ask") if r.get("verdict") == "CONTACT" else r.get("reason")
                print(f"  {LABELS[r['verdict']]}: {oid} {r.get('organization', '')[:40]}: {str(extra)[:90]}")
    if total:
        print(f"\nTo publish all {total}: python3 scripts/pricing/publish.py --by <github-name>")
    print(f"Open items: {verify.write_queue(root).relative_to(root)}")
    print()
    print("\n".join(reports.digest_lines() if report_lines is None else report_lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
