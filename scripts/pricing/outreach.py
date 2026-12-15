#!/usr/bin/env python3
"""
Draft this month's emails to centers whose schedule needs something only they can provide (verdict CONTACT).

  python3 scripts/pricing/outreach.py --month             # this month
  python3 scripts/pricing/outreach.py --month 2027-01

Writes one short plain-text email per open CONTACT item to .cache/pricing/outreach/<oid>.txt and an index
.cache/pricing/outreach/<YYYY-MM>.md. It only writes files: a person reads, edits, addresses and sends each one.
Drafts already written are kept as they are (including hand edits); a center drops out once its schedule is
published or rejected.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import DEFAULT_ASK  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SITE = "communityhealthfinder.org"

TEMPLATE = """\
Subject: Request: your current sliding fee discount schedule

To: {org} (patient services or billing)
{where}

Hello,

I help run {site}, a free public directory that helps people find community health centers and see what
they would pay on the sliding fee discount program. We list {org} and want the prices we show to match
yours exactly.

Could you send us {ask}? A copy of the current sliding fee discount schedule, showing the income (percent of
the federal poverty guidelines) range for each level and the fee at each level, would be ideal. A link to it
on your website works too.

We only publish what your schedule states, with a link to the source, and tell patients to confirm with you.

Thank you,
[Your name]
{site}
"""


def open_contacts(root: Path) -> list:
    out = []
    for vf in sorted((root / "pricing" / "reviews").glob("*-verify.json")):
        v = json.loads(vf.read_text(encoding="utf-8"))
        for oid, r in sorted(v.get("results", {}).items()):
            if r.get("verdict") != "CONTACT":
                continue
            if (root / "pricing" / "data" / f"{oid}.json").exists() or \
                    (root / "pricing" / "rejected" / f"{oid}.json").exists():
                continue
            out.append({**r, "oid": oid, "state": v.get("state")})
    return out


def websites(root: Path, oid: str) -> list:
    p = root / ".cache" / "pricing" / "candidates" / f"{oid}.json"
    return json.loads(p.read_text(encoding="utf-8")).get("websites", []) if p.exists() else []


def main(argv=None, root=ROOT, today=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--month", nargs="?", const="", required=True, metavar="YYYY-MM")
    a = ap.parse_args(argv)
    month = a.month or (today or date.today()).strftime("%Y-%m")
    out_dir = root / ".cache" / "pricing" / "outreach"
    out_dir.mkdir(parents=True, exist_ok=True)
    new = []
    for c in open_contacts(root):
        path = out_dir / f"{c['oid']}.txt"
        if path.exists():
            continue
        sites = websites(root, c["oid"])
        where = f"(find the contact address on {', '.join(sites)})" if sites else "(find the contact address on their website)"
        ask = (c.get("ask") or "").strip() or DEFAULT_ASK
        path.write_text(TEMPLATE.format(org=c.get("organization") or c["oid"], where=where, site=SITE, ask=ask),
                        encoding="utf-8")
        new.append(c)
    index = out_dir / f"{month}.md"
    lines = [f"# Outreach drafts, {month}", "", "Read, edit, address and send each one yourself.", ""]
    lines += [f"- {c['state']} {c['oid']} {c.get('organization', '')}: `{(out_dir / (c['oid'] + '.txt'))}`"
              for c in new]
    if new or not index.exists():
        index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(new)} new outreach draft(s) in {out_dir}; index {index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
