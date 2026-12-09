"""Batch report: what is ready to approve, what needs a look, and what had no document."""
import json
from datetime import date
from pathlib import Path

SECTIONS = [("clean", "Ready to approve"), ("concerns", "Concerns"), ("unchanged", "Unchanged"),
            ("no_document", "No document (needs discovery)"),
            ("not_schedule", "Not a price schedule (back to discovery)"), ("error", "Errors")]


def _money(a):
    if a is None:
        return "—"
    if isinstance(a, bool) or not isinstance(a, (int, float)):
        return str(a)
    return f"${a:,.0f}" if float(a).is_integer() else f"${a:,.2f}"


def _as_dict(c):
    return c.to_dict() if hasattr(c, "to_dict") else c


def write_report(scope: str, results: list[dict], out_dir: Path, today: date) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir / f"{today.isoformat()}-{scope}"
    counts = {k: sum(r["status"] == k for r in results) for k, _ in SECTIONS}
    cost = sum(r.get("cost_usd", 0) for r in results)
    lines = [f"# Pricing batch {scope} — {today.isoformat()}", "",
             f"{counts['clean']} clean · {counts['concerns']} with concerns · {counts['unchanged']} unchanged · "
             f"{counts['no_document']} no document · {counts['not_schedule']} not a schedule · {counts['error']} errors · model cost ${cost:.2f} (equivalent)", ""]
    for status, title in SECTIONS:
        group = [r for r in results if r["status"] == status]
        lines += [f"## {title}", ""]
        if not group:
            lines += ["None.", ""]
            continue
        for r in group:
            lines.append(f"- **{r['oid']}** {r['organization']}" + (f" — `{r['draft_path']}`" if r.get("draft_path") else ""))
            for svc, amts in (r.get("headline") or {}).items():
                lines.append(f"  - {svc} " + " / ".join(_money(a) for a in amts))
            for c in map(_as_dict, r.get("concerns") or []):
                detail = f" — row: {c['row']}" if c.get("row") else ""
                vals = f" — values: {json.dumps(c['values'])}" if c.get("values") is not None else ""
                lines.append(f"  - `{c['code']}` {c['message']}{detail}{vals}")
        lines.append("")
    md = base.with_suffix(".md")
    md.write_text("\n".join(lines), encoding="utf-8")
    js = base.with_suffix(".json")
    js.write_text(json.dumps({"scope": scope, "date": today.isoformat(),
                              "results": [{**r, "concerns": [_as_dict(c) for c in r.get("concerns") or []]} for r in results]},
                             indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return md, js
