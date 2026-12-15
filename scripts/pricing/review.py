#!/usr/bin/env python3
"""
Human review of draft fee schedules. Nothing reaches the public site without this step.

  python3 scripts/pricing/review.py                         # list drafts waiting for review
  python3 scripts/pricing/review.py 0417140                 # show a draft as a table, to compare with the source PDF
  python3 scripts/pricing/review.py 0417140 --approve --by your-github-name
                                                            # mark verified and move to pricing/data/ (published on next build)

Sample-then-bulk review (one state at a time; see pricing/README.md):
  python3 scripts/pricing/review.py --sample KY             # draw ~10% of the ready drafts (saved, never re-rolled)
  python3 scripts/pricing/review.py --html KY               # local page: the sample, then every draft with concerns
  python3 scripts/pricing/review.py <oid> --approve --by <you>          # each sampled draft, checked against its source
  python3 scripts/pricing/review.py --reject <oid> --why "..."          # a draft that is wrong
  python3 scripts/pricing/review.py --approve-ready KY --by <you>       # the rest of the ready group
"""
import argparse
import html
import json
import math
import random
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


def _dirs(root: Path) -> dict:
    p = root / "pricing"
    return {"drafts": p / "drafts", "data": p / "data", "reviews": p / "reviews", "rejected": p / "rejected",
            "reports": p / "reports"}


def _rel(root: Path, path: Path) -> str:
    return str(path.relative_to(root))


def latest_report(root: Path, st: str) -> Path:
    """The newest transcription report for a state: pricing/reports/<date>-<ST>.json."""
    reports = sorted(_dirs(root)["reports"].glob(f"????-??-??-{st}.json"))
    if not reports:
        sys.exit(f"No transcription report for {st}; run transcribe.py --state {st} first.")
    return reports[-1]


def ready_oids(report: dict) -> list:
    """The ready-to-approve group: both passes agree and no rule concerns."""
    return sorted(r["oid"] for r in report["results"]
                  if r.get("status") == "clean" and not r.get("concerns") and r.get("draft_path"))


def sample_path(root: Path, st: str) -> Path:
    return _dirs(root)["reviews"] / f"{st}-sample.json"


def make_sample(root: Path, st: str, rate: float = 0.1, seed=None, resample: bool = False, today=None) -> dict:
    """Draw the spot-check sample once. Re-running returns the saved sample; only resample draws again (recorded)."""
    path = sample_path(root, st)
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if old and not resample:
        print(f"Sample already drawn on {old['date']} ({_rel(root, path)}); not re-rolled. Use --resample to draw again.")
        _print_sample(old)
        return old
    rep_path = latest_report(root, st)
    ready = ready_oids(json.loads(rep_path.read_text(encoding="utf-8")))
    if seed is None:
        seed = random.SystemRandom().randrange(1, 10**9)
    n = len(ready) if len(ready) <= 2 else min(len(ready), max(2, math.ceil(rate * len(ready))))
    oids = sorted(random.Random(seed).sample(ready, n))
    rec = {"state": st, "date": (today or date.today()).isoformat(), "report": _rel(root, rep_path),
           "rate": rate, "seed": seed, "ready": ready, "oids": oids}
    if old:
        rec["previous"] = old.pop("previous", []) + [old]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    _print_sample(rec)
    return rec


def _print_sample(s: dict):
    print(f"{s['state']}: {len(s['ready'])} ready draft(s); check these {len(s['oids'])} against their source:")
    for oid in s["oids"]:
        print(f"  python3 scripts/pricing/review.py {oid}")
    print("Approve each with --approve --by <you> (or --reject <oid> --why \"...\"), then:\n"
          f"  python3 scripts/pricing/review.py --approve-ready {s['state']} --by <you>")


def approve(root: Path, oid: str, by: str, method: str = "individual", sample_file=None, today=None,
            verify_file=None) -> dict:
    """Mark a draft verified and move it to pricing/data/. The one code path for single and bulk approval."""
    d = _dirs(root)
    path = d["drafts"] / f"{oid}.json"
    if not path.exists():
        sys.exit(f"No draft {_rel(root, path)}")
    if not by:
        sys.exit("--approve needs --by <your-github-name>")
    rec = json.loads(path.read_text(encoding="utf-8"))
    rec.update(status="verified", verified_by=by, verified_on=(today or date.today()).isoformat(),
               review_method=method)
    if sample_file:
        rec["review_sample"] = sample_file
    if verify_file:
        rec["review_verify"] = verify_file
    errs = check(rec, published=True)
    if errs:
        sys.exit(f"Cannot approve {oid}; fix these first:\n  - " + "\n  - ".join(errs))
    d["data"].mkdir(parents=True, exist_ok=True)
    (d["data"] / f"{oid}.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    path.unlink()
    return rec


def reject(root: Path, oid: str, why: str, today=None) -> Path:
    """Take a wrong draft out of review: pricing/rejected/<oid>.json keeps it with the reason."""
    if not (why or "").strip():
        sys.exit("--reject needs --why \"<what is wrong>\"")
    d = _dirs(root)
    path = d["drafts"] / f"{oid}.json"
    if not path.exists():
        sys.exit(f"No draft {_rel(root, path)}")
    out = d["rejected"] / f"{oid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"oid": oid, "rejected_on": (today or date.today()).isoformat(), "reason": why.strip(),
                               "record": json.loads(path.read_text(encoding="utf-8"))},
                              indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    path.unlink()
    print(f"Rejected {oid}: moved to {_rel(root, out)}.")
    return out


def approve_ready(root: Path, st: str, by: str, today=None) -> list:
    """Approve the rest of the ready group, only after every sampled draft was approved individually."""
    if not by:
        sys.exit("--approve-ready needs --by <your-github-name>")
    d = _dirs(root)
    spath = sample_path(root, st)
    if not spath.exists():
        sys.exit(f"No sample for {st}; run --sample {st} and check it first.")
    s = json.loads(spath.read_text(encoding="utf-8"))
    rejected = [o for o in s["oids"] if (d["rejected"] / f"{o}.json").exists()]
    if rejected:
        sys.exit(f"Sampled draft(s) {', '.join(rejected)} were rejected, so {st} cannot be bulk-approved. "
                 "Review the rest one by one.")
    pending = [o for o in s["oids"] if not (d["data"] / f"{o}.json").exists()]
    if pending:
        sys.exit(f"Approve every sampled draft first; still waiting: {', '.join(pending)}")
    current = ready_oids(json.loads(latest_report(root, st).read_text(encoding="utf-8")))
    if current != s["ready"]:
        sys.exit(f"The {st} report changed after the sample was drawn; run --sample {st} --resample.")
    done, skipped = [], []
    for oid in s["ready"]:
        if oid in s["oids"] or (d["data"] / f"{oid}.json").exists():
            continue
        if not (d["drafts"] / f"{oid}.json").exists():
            skipped.append(oid)  # rejected or removed since the report
            continue
        approve(root, oid, by, method="sample", sample_file=_rel(root, spath), today=today)
        done.append(oid)
    print(f"{st}: approved {len(done)} draft(s) on the strength of the {len(s['oids'])}-draft sample"
          + (f"; skipped {len(skipped)} no longer in drafts ({', '.join(skipped)})" if skipped else "")
          + ". Drafts with concerns were not touched. Commit and push to publish.")
    return done


def _table_html(rec: dict) -> str:
    e = html.escape
    heads = "".join(f"<th>≤{t['max_fpg']:g}%{(' ' + e(t['label'])) if t.get('label') else ''}</th>" for t in rec["tiers"])
    rows = []
    for f in rec["fees"]:
        cells = "".join(f"<td>{e(money(t, a))}</td>" for t, a in zip(level_types(f), f["amounts"]))
        extra = " · ".join(x for x in (f.get("unit"), f.get("note")) if x)
        rows.append(f"<tr><th>{'★ ' if f.get('primary') else ''}{e(f['service'])}: {e(f['item'])}"
                    f"{('<br><small>' + e(extra) + '</small>') if extra else ''}</th>{cells}</tr>")
    return f"<table><tr><th></th>{heads}</tr>{''.join(rows)}</table>"


def _local_docs(root: Path, oid: str) -> list:
    p = root / ".cache" / "pricing" / "candidates" / f"{oid}.json"
    if not p.exists():
        return []
    return [str(root / doc["file"]) for doc in json.loads(p.read_text(encoding="utf-8")).get("docs", [])
            if doc.get("file")]


def render_html(root: Path, st: str) -> Path:
    """A local page for the reviewer: the sample first, then every draft with concerns. Never published."""
    e = html.escape
    d = _dirs(root)
    report = json.loads(latest_report(root, st).read_text(encoding="utf-8"))
    spath = sample_path(root, st)
    sample = json.loads(spath.read_text(encoding="utf-8"))["oids"] if spath.exists() else []
    concerns = {r["oid"]: r["concerns"] for r in report["results"] if r.get("status") == "concerns"}
    sections = [("Sample: check every number, then approve or reject", sample),
                ("Concerns: always reviewed one by one", sorted(concerns))]
    parts = []
    for title, oids in sections:
        parts.append(f"<h2>{e(title)} ({len(oids)})</h2>")
        for oid in oids:
            path = d["drafts"] / f"{oid}.json"
            if not path.exists():
                if (d["data"] / f"{oid}.json").exists():
                    state = "Already approved."
                elif (d["rejected"] / f"{oid}.json").exists():
                    state = "Rejected."
                else:
                    state = "No draft was written: the transcription failed its checks. A person needs to transcribe it."
                name = next((r["organization"] for r in report["results"] if r["oid"] == oid), oid)
                cons = "".join(f"<li>{e(c.get('message', ''))}</li>" for c in concerns.get(oid, []))
                docs = "".join(f"<li><a href=\"{e(Path(f).as_uri())}\">{e(f)}</a></li>" for f in _local_docs(root, oid))
                parts.append(f"<section><h3>{e(name)} <small>({e(oid)})</small></h3><p>{e(state)}</p>"
                             f"{('<ul class=c>' + cons + '</ul>') if cons else ''}"
                             f"{('<p>Local copies:</p><ul>' + docs + '</ul>') if docs else ''}</section>")
                continue
            rec = json.loads(path.read_text(encoding="utf-8"))
            docs = "".join(f"<li><a href=\"{e(Path(f).as_uri())}\">{e(f)}</a></li>" for f in _local_docs(root, oid))
            cons = "".join(f"<li>{e(c.get('message', ''))}</li>" for c in concerns.get(oid, []))
            parts.append(
                f"<section><h3>{e(rec['organization'])} <small>({e(oid)})</small></h3>"
                f"<p>Source: <a href=\"{e(rec['source_url'])}\">{e(rec['source_url'])}</a>"
                f"{(' (page ' + e(str(rec['source_page'])) + ')') if rec.get('source_page') else ''}"
                f" · effective {e(str(rec['effective']))} · FPG {e(str(rec['fpg_year']))}</p>"
                f"{('<p>Local copies:</p><ul>' + docs + '</ul>') if docs else ''}"
                f"{('<p><b>Concerns</b></p><ul class=c>' + cons + '</ul>') if cons else ''}"
                f"{_table_html(rec)}"
                f"<p>Above {rec['tiers'][-1]['max_fpg']:g}% FPG: full charge.</p>"
                f"{('<p>Notes: ' + e(rec['notes']) + '</p>') if rec.get('notes') else ''}"
                f"<pre>python3 scripts/pricing/review.py {e(oid)} --approve --by &lt;you&gt;\n"
                f"python3 scripts/pricing/review.py --reject {e(oid)} --why \"&lt;what is wrong&gt;\"</pre></section>")
    page = ("<!DOCTYPE html><html lang=en><meta charset=utf-8>"
            f"<title>Review {e(st)}</title><style>body{{font:14px system-ui;max-width:1100px;margin:2em auto}}"
            "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:3px 6px;text-align:left}"
            "section{border-top:2px solid #333;margin:2em 0}.c li{color:#a00}pre{background:#eee;padding:6px}</style>"
            f"<h1>Review {e(st)}: {len(sample)} sampled, {len(concerns)} with concerns</h1>"
            f"<p>Local review page; not published. Report: {e(_rel(root, latest_report(root, st)))}</p>"
            + "".join(parts) + "</html>")
    out = root / ".cache" / "pricing" / f"review_{st}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("oid", nargs="?")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--by", help="your GitHub username (required with --approve / --approve-ready)")
    ap.add_argument("--sample", metavar="ST", help="draw the spot-check sample for a state")
    ap.add_argument("--rate", type=float, default=0.1)
    ap.add_argument("--resample", action="store_true", help="draw a new sample (the old one is kept in the file)")
    ap.add_argument("--reject", metavar="OID")
    ap.add_argument("--why")
    ap.add_argument("--approve-ready", metavar="ST")
    ap.add_argument("--html", metavar="ST")
    a = ap.parse_args()

    if a.sample:
        make_sample(ROOT, a.sample.upper(), rate=a.rate, resample=a.resample)
        return 0
    if a.reject:
        reject(ROOT, a.reject, a.why)
        return 0
    if a.approve_ready:
        approve_ready(ROOT, a.approve_ready.upper(), a.by)
        return 0
    if a.html:
        render_html(ROOT, a.html.upper())
        return 0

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
    approve(ROOT, a.oid, a.by)
    print(f"\n✓ Approved. Moved to pricing/data/{a.oid}.json. Commit and push to publish.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
