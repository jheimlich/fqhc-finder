#!/usr/bin/env python3
"""
Reports from the center-page forms (functions/api/report.js): wrong prices, closed sites, schedules sent by centers.

  python3 scripts/reports.py                 # list open reports (the daily digest shows the same list)
  python3 scripts/reports.py --show 8        # one report in full, with the reply email if the center left one
  python3 scripts/reports.py --resolve 7 8   # mark handled; erases any email

Nothing here changes the site. A schedule link goes through the normal pricing pipeline (transcribe, verify, a
person's yes); a wrong-price report means re-checking that center's schedule. Needs `npx wrangler@4 login` once.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from usage_report import query as d1_query  # noqa: E402

KIND = {"price": "wrong price", "info": "wrong phone/address/hours", "closed": "location closed",
        "schedule": "schedule sent", "other": "other"}
OPEN_SQL = "SELECT id, day, oid, kind, note, url, email, lang FROM reports WHERE status = 'open' ORDER BY id"


def open_reports(query=d1_query) -> list:
    return query(OPEN_SQL)


def lines(rows) -> list:
    if not rows:
        return ["Reports from visitors: none open."]
    out = [f"Reports from visitors: {len(rows)} open (python3 scripts/reports.py --resolve <id> when handled)"]
    for r in rows:
        lang = f" ({r['lang']})" if r.get("lang") == "es" else ""
        said = "; ".join(x for x in (r.get("note", "")[:120], r.get("url", "")) if x)
        reply = " [wants a reply]" if r.get("email") else ""
        out.append(f"  #{r['id']} {r['day']} {r['oid']} {KIND.get(r['kind'], r['kind'])}{lang}: {said}{reply}")
    return out


def digest_lines(query=d1_query) -> list:
    try:
        return lines(open_reports(query))
    except (SystemExit, Exception) as e:  # noqa: BLE001  the pricing digest must still print
        return [f"Reports from visitors: couldn't check ({str(e)[:120]})"]


def resolve_sql(ids, today: str) -> str:
    nums = [int(i) for i in ids if str(i).isdigit()]
    if len(nums) != len(ids) or not nums:
        raise ValueError(f"report ids must be whole numbers: {ids}")
    return (f"UPDATE reports SET status = 'resolved', resolved = '{date.fromisoformat(today).isoformat()}', "
            f"email = '' WHERE id IN ({', '.join(map(str, nums))}) AND status = 'open'")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", type=int)
    ap.add_argument("--resolve", nargs="+")
    a = ap.parse_args(argv)
    if a.resolve:
        d1_query(resolve_sql(a.resolve, date.today().isoformat()))
        print(f"Resolved {', '.join(a.resolve)}; any email erased.")
        return 0
    if a.show:
        for r in d1_query(f"SELECT * FROM reports WHERE id = {int(a.show)}"):
            for k, v in r.items():
                print(f"{k}: {v}")
        return 0
    print("\n".join(lines(open_reports())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
