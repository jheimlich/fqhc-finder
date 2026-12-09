#!/usr/bin/env python3
"""
Gap report from the site's anonymous usage counts (D1 database fqhc-counts).

  python3 scripts/usage_report.py                    # last 30 days
  python3 scripts/usage_report.py --since 2026-12-01

Needs Cloudflare's CLI logged in once: npx wrangler@4 login. Writes .cache/usage/<today>.md.
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = "fqhc-counts"
TOP = 25

QUERIES = {
    "totals": "SELECT event, SUM(n) AS n FROM counts WHERE day >= '{since}' GROUP BY event",
    "by_state": ("SELECT state, SUM(n) AS searches, SUM(CASE WHEN found IN ('0','no_place') THEN n ELSE 0 END) AS none, "
                 "SUM(CASE WHEN priced = '0' THEN n ELSE 0 END) AS unpriced FROM counts "
                 "WHERE event = 'search' AND day >= '{since}' GROUP BY state ORDER BY searches DESC"),
    "gaps_zip3": ("SELECT zip3, state, SUM(n) AS searches, SUM(CASE WHEN found IN ('0','no_place') THEN n ELSE 0 END) AS none "
                  "FROM counts WHERE event = 'search' AND day >= '{since}' GROUP BY zip3, state"),
    "no_prices_zip3": ("SELECT zip3, state, SUM(n) AS searches, SUM(CASE WHEN priced = '0' THEN n ELSE 0 END) AS none "
                       "FROM counts WHERE event = 'search' AND found NOT IN ('0','no_place') AND day >= '{since}' "
                       "GROUP BY zip3, state"),
    "clicks_by_state": ("SELECT state, event, SUM(n) AS n FROM counts WHERE event IN ('call','directions','website') "
                        "AND day >= '{since}' GROUP BY state, event"),
}


def query(sql: str, runner=subprocess.run) -> list:
    argv = ["npx", "wrangler@4", "d1", "execute", DB, "--remote", "--json", "--command", sql]
    proc = runner(argv, capture_output=True, text=True, cwd=ROOT)
    if proc.returncode != 0:
        raise SystemExit(f"wrangler failed ({(proc.stderr or proc.stdout).strip()[:200]}). "
                         "If you are not logged in, run `npx wrangler@4 login` first.")
    out = json.loads(proc.stdout)
    return out[0].get("results", []) if out else []


def _pct(a, b):
    return f"{a:,} of {b:,} ({round(100 * a / b)}%)" if b else "—"


def _area(r):
    return f"{r['zip3']}xx ({r['state']})" if r.get("zip3") else f"{r.get('state') or 'unknown'} (city or near-me searches)"


def _ranked(rows, title, what):
    rows = sorted((r for r in rows if r.get("none")), key=lambda r: (-r["none"], -r["searches"]))[:TOP]
    lines = [f"## {title}", ""]
    if not rows:
        return lines + ["None.", ""]
    lines += [f"| Area | {what} |", "|---|---|"] + [f"| {_area(r)} | {_pct(r['none'], r['searches'])} |" for r in rows]
    return lines + [""]


def build_report(data: dict, since: str, today: str) -> str:
    totals = {r["event"]: r["n"] for r in data.get("totals", [])}
    lines = [f"# Usage counts {since} to {today}", ""]
    if not any(data.get(k) for k in QUERIES):
        return "\n".join(lines + ["No counts yet.", ""])
    lines += [f"**{totals.get('search', 0):,} searches, {totals.get('call', 0):,} calls, "
              f"{totals.get('directions', 0):,} directions, {totals.get('website', 0):,} website visits, "
              f"{totals.get('calculator', 0):,} price checks, {totals.get('view', 0):,} page views.**", ""]
    lines += ["## Searches by state", "", "| State | Searches | Found no center | No prices nearby |", "|---|---|---|---|"]
    for r in data.get("by_state", []):
        lines.append(f"| {r.get('state') or 'unknown'} | {r['searches']:,} | {_pct(r['none'], r['searches'])} | "
                     f"{_pct(r['unpriced'], r['searches'])} |")
    lines.append("")
    lines += _ranked(data.get("gaps_zip3", []), "Searches that found no center", "Searches with no center nearby")
    lines += _ranked(data.get("no_prices_zip3", []), "Searches with no prices nearby", "Searches where no nearby center has prices")
    clicks = {}
    for r in data.get("clicks_by_state", []):
        clicks.setdefault(r.get("state") or "unknown", {})[r["event"]] = r["n"]
    lines += ["## Clicks by state", "", "| State | Calls | Directions | Website |", "|---|---|---|---|"]
    for st, c in sorted(clicks.items(), key=lambda kv: -sum(kv[1].values())):
        lines.append(f"| {st} | {c.get('call', 0):,} | {c.get('directions', 0):,} | {c.get('website', 0):,} |")
    return "\n".join(lines + [""])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--since", default=(date.today() - timedelta(days=30)).isoformat())
    a = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.since):
        raise SystemExit("--since must be a date like 2026-12-01")
    data = {k: query(sql.format(since=a.since)) for k, sql in QUERIES.items()}
    today = date.today().isoformat()
    out = ROOT / ".cache" / "usage" / f"{today}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_report(data, a.since, today), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
