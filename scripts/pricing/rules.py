"""Rule checks on a transcribed schedule, beyond what validate.py enforces. Each finding is a Concern."""
from datetime import date
from urllib.parse import urlparse

from concerns import Concern
from validate import check, level_types

HEADLINE_LIMIT = 100  # dollars; a headline (primary) flat price above this needs a person's look


def current_guideline_year(today: date) -> int:
    """New poverty guidelines count from Feb 15 (HHS publishes them in mid/late January)."""
    return today.year if (today.month, today.day) >= (2, 15) else today.year - 1


def _host(url) -> str:
    h = (urlparse(str(url or "")).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _on(host: str, domains: set) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains if d)


def _not_monotonic(fee: dict) -> bool:
    """Compares neighboring priced levels of the same type; a flat nominal fee next to a percent can't be ordered."""
    vals = [(t, a) for t, a in zip(level_types(fee), fee.get("amounts") or []) if isinstance(a, (int, float))]
    for (ta, a), (tb, b) in zip(vals, vals[1:]):
        if ta != tb:
            continue
        if ta == "percent_discount" and b > a:   # discounts shrink as income rises
            return True
        if ta != "percent_discount" and b < a:   # flat / cost-plus prices grow as income rises
            return True
    return False


def rule_checks(oid: str, record: dict, review: dict, ctx: dict) -> list[Concern]:
    out = []
    errs = check(record, published=False)
    if errs:
        out.append(Concern(oid, "invalid_record", "The transcription doesn't fit the record format: " + "; ".join(errs)))

    year = record.get("fpg_year")
    if isinstance(year, int) and year < current_guideline_year(ctx["today"]) and ctx.get("source_kind") != "hrsa_foia":
        out.append(Concern(oid, "fpg_year_behind",
                           f"Uses {year} poverty guidelines; {current_guideline_year(ctx['today'])} guidelines are out."))

    seen = review.get("fpg_base_seen")
    if seen is not None:
        region = ctx.get("state") if ctx.get("state") in ("AK", "HI") else "contiguous"
        table = ctx["fpg"].get(str(year), {}).get(region)
        if table is None:
            out.append(Concern(oid, "fpg_income_mismatch", f"No {year} poverty guidelines in pricing/fpg.json to check against."))
        elif seen != table["base"]:
            out.append(Concern(oid, "fpg_income_mismatch",
                               f"Document's 100% income for 1 person is ${seen:,}; {year} guidelines say ${table['base']:,}.",
                               values=[seen, table["base"]]))

    if not review.get("effective_stated", True):
        out.append(Concern(oid, "no_effective_date", f"No effective date printed; {record.get('effective')} is a best guess."))

    tiers = [t.get("max_fpg") for t in record.get("tiers", []) if isinstance(t, dict)]
    if tiers and (tiers[-1] != 200 or tiers[0] > 100):
        out.append(Concern(oid, "tier_bounds", f"Tiers {tiers}: expected the first to end at or below 100% and the last at 200%.",
                           values=tiers))

    for f in record.get("fees", []):
        if not isinstance(f, dict):
            continue
        if _not_monotonic(f):
            out.append(Concern(oid, "not_monotonic", "Price moves the wrong way as income rises.", row=f.get("item"),
                               values=f.get("amounts")))
        if f.get("primary") and any(t == "flat" and isinstance(a, (int, float)) and a > HEADLINE_LIMIT
                                    for t, a in zip(level_types(f), f.get("amounts") or [])):
            out.append(Concern(oid, "headline_high", f"Headline {f.get('service')} price is over ${HEADLINE_LIMIT}.",
                               row=f.get("item"), values=f.get("amounts")))

    own = {_host(w) for w in ctx.get("websites", [])}
    src = _host(record.get("source_url"))
    if not (_on(src, own) or _on(src, {"hrsa.gov"}) or _on(_host(ctx.get("found_on")), own)):
        out.append(Concern(oid, "off_domain_source", f"Source is on {src}, not the center's own website or linked from it.",
                           values=[record.get("source_url")]))

    if review.get("omitted"):
        out.append(Concern(oid, "omitted_content", "Parts of the schedule were not captured: " + "; ".join(review["omitted"])))
    return out
